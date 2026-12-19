#!/usr/bin/env python3
# 정의되지 않은 절점을 가리키는 요소에 split · refine · 차수 올림(hex20 · tet10 · quad8 · tria6 · elform)이 새 절점을 짐작하지 않고 rc 1 인지 보는 회귀 시험(11차 검토 D2)
"""대상 요소가 정의되지 않은 절점을 가리킬 때(2026-12-14 · 11차 검토 D2).

왜 이 시험이 있나.

  split · refine · hex20(과 tet10 · quad8 · tria6 · elform 올림)은 대상 요소의 절점 자리에서 새 절점(자식 · 중간절점)의 자리를 셈한다.
  절점 정의가 없는 덱(절점이 다른 파일에 있는 인클루드 조각 — examples/extract-parts/part2_include.k)에서 split 은 미초기화 좌표(실행마다
  다름)를, 나머지는 원점 좌표의 새 절점을 지어 rc 0 이었다. 주 덱 요소의 절점이 인클루드에만 있어도 같았다(펼치지 않으면 인클루드의
  *NODE 를 읽지 않는다). 이제 「<op>: 대상 요소가 정의되지 않은 절점 N 개를 가리킨다(첫째 절점 · 요소) — … flatten_includes: true …」
  와 rc 1 · 출력 없음이다.

무엇을 보나(덱 — 육면체 하나 · 사면체 하나 · 사각 셸 하나 · 삼각 셸 하나 가운데 하나, PID 1 · 섹션 · 재질은 주 덱).
  op 열넷 — assemble split(z) · split(자동 방향) · refine 육면체 · refine 셸 · hex20 · tet10 · quad8 · tria6 · elform 23 육면체 · elform 16 사면체 ·
  elform 23 셸 · 단독 refine · 단독 convert hex20 · 단독 elform 23.
  U-1 ★절점이 하나도 없는 덱 × op 열넷 → rc 1 · 글(op 이름 · 절점 수 · flatten_includes) · 출력 없음
  U-2 ★절점 하나(2)만 없는 덱 × op 열넷 → rc 1 · 「절점 1 개를 가리킨다(첫째 절점 2 · 요소 1)」
  U-3 ★주 덱 요소의 절점이 인클루드에만 있는 덱(펼치지 않음) × op 열넷 → rc 0 · 펼친 산출(U-4)과 요소 줄이 같고 산출 절점 + 인클루드 절점이
      펼친 산출의 절점과 같다(2026-12-19 · 사용자 결정 B1 (가) — 펼치지 않은 인클루드의 *NODE 를 자리 셈에 쓴다 · 12-14 판은 rc 1 · 그 앞 판은
      원점 · 미초기화 좌표의 새 절점으로 rc 0)
  U-4 같은 덱을 flatten_includes: true 로 × op 열넷 → rc 0 · 절점이 모두 [0, 1] 상자 안 · 자리가 겹치는 절점 없음
  U-5 절점이 다 있는 덱 × op 열넷 → rc 0 · 절점이 모두 상자 안 · 자리가 겹치는 절점 없음(지나감)
  U-6 같은 실행의 split → split(뒤 split 이 앞 split 이 더한 절점을 쓴다) → rc 0 · 요소 넷 · 겹치는 절점 없음
  U-7 ★저장소 예제 examples/extract-parts/part2_include.k 에 refine · hex20 · split(z) → rc 1 · 출력 없음
  시작 판(D2 앞)에서 빨강 — ★(split 자동 방향은 예전에도 rc 1 「cannot read node」 — 글이 다르다). U-3 은 12-14 판(rc 1)에서도 빨강.

usage: test_undefined_nodes_ops.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
HEX = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
SHELL_SEC = "*SECTION_SHELL\n         1         2\n       1.0       1.0       1.0       1.0\n"
KINDS = {   # 섹션 · 요소 카드 · 절점 수 · 요소가 가리키는 서로 다른 절점 수
    "hex": ("*SECTION_SOLID\n         1         1\n",
            "*ELEMENT_SOLID\n       1       1       1       2       3       4       5       6       7       8\n", 8, 8),
    "tet": ("*SECTION_SOLID\n         1        10\n",
            "*ELEMENT_SOLID\n       1       1       1       2       3       5       5       5       5       5\n", 5, 4),
    "quad": (SHELL_SEC, "*ELEMENT_SHELL\n       1       1       1       2       3       4\n", 4, 4),
    "tri": (SHELL_SEC, "*ELEMENT_SHELL\n       1       1       1       2       3       3\n", 3, 3),
}
OPS = [   # 이름 · 명령 · 설정(op 줄) · 덱 꼴 · 글의 op 이름
    ("split z", "assemble", "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n", "hex", "split"),
    ("split 자동 방향", "assemble", "  - type: split\n    target_pid: 1\n    divisions: 2\n", "hex", "split"),
    ("refine 육면체", "assemble", "  - type: refine\n    target_pid: 1\n    ratio: 2\n", "hex", "refine"),
    ("refine 셸", "assemble", "  - type: refine\n    target_pid: 1\n    ratio: 2\n", "quad", "refine"),
    ("hex20", "assemble", "  - type: hex20\n    target_pid: 1\n", "hex", "hex20"),
    ("tet10", "assemble", "  - type: tet10\n    target_pid: 1\n", "tet", "tet10"),
    ("quad8", "assemble", "  - type: quad8\n    target_pid: 1\n", "quad", "quad8"),
    ("tria6", "assemble", "  - type: tria6\n    target_pid: 1\n", "tri", "tria6"),
    ("elform 23 육면체", "assemble", "  - type: elform\n    target_pid: 1\n    target_elform: 23\n", "hex", "elform"),
    ("elform 16 사면체", "assemble", "  - type: elform\n    target_pid: 1\n    target_elform: 16\n", "tet", "elform"),
    ("elform 23 셸", "assemble", "  - type: elform\n    target_pid: 1\n    target_elform: 23\n", "quad", "elform"),
    ("단독 refine", "refine", "target_pid: 1\nratio: 2\n", "hex", "refine"),
    ("단독 convert hex20", "convert", "type: hex20\ntarget_pid: 1\n", "hex", "hex20"),
    ("단독 elform 23", "elform", "target_pid: 1\ntarget_elform: 23\n", "hex", "elform"),
]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-700:]))
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def deck(kind, missing=(), inc=False):
    """(주 덱, 인클루드 글 또는 None) — missing 은 빼는 절점 번호."""
    sec, el, npts, _ = KINDS[kind]
    nodes = "".join("%8d%16.6f%16.6f%16.6f\n" % (i + 1, *p) for i, p in enumerate(HEX[:npts]) if (i + 1) not in missing)
    body = "*PART\npart one\n         1         1         1\n" + sec + "*MAT_ELASTIC\n         1    7.8e-9  210000.0       0.3\n" + el
    if inc:
        return "*KEYWORD\n*INCLUDE\nnodes.k\n" + body + "*END\n", "*KEYWORD\n*NODE\n" + nodes + "*END\n"
    return "*KEYWORD\n" + ("*NODE\n" + nodes if nodes else "") + body + "*END\n", None


def run_op(binary, root, tag, op, main, inc_text, head=""):
    _, cmd, ops, _, _ = op
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "m.k"), main)
    if inc_text:
        write(os.path.join(d, "nodes.k"), inc_text)
    if cmd == "assemble":
        write(os.path.join(d, "c.yaml"), "base_model: m.k\noutput: o\n" + head + "operations:\n" + ops)
    else:
        write(os.path.join(d, "c.yaml"), "model: m.k\noutput: o.k\n" + head + ops)
    p = subprocess.run([binary, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
    out_path = os.path.join(d, "o.k")
    text = open(out_path, encoding="utf-8", errors="replace").read() if os.path.exists(out_path) else None
    return p.returncode, p.stdout + p.stderr, text


def nodes_of(text):
    """*NODE 블록의 (번호, x, y, z) — 쉼표 꼴 · 8/16 칸 꼴."""
    out, on = [], False
    for l in text.split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if not on or l.startswith("$") or not l.strip():
            continue
        c = l.split(",") if "," in l else [l[0:8], l[8:24], l[24:40], l[40:56]]
        out.append((int(c[0]), float(c[1] or 0), float(c[2] or 0), float(c[3] or 0)))
    return out


def node_set(ns):
    return sorted((n, round(x, 6), round(y, 6), round(z, 6)) for n, x, y, z in ns)


def elems_of(text):
    """*ELEMENT 블록의 데이터 줄(빈칸을 접은 꼴) — 펼친 산출과 견준다."""
    out, on = [], False
    for l in (text or "").split("\n"):
        if l.startswith("*"):
            on = l.upper().startswith("*ELEMENT")
            if on: out.append(l.split()[0].upper())
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append(" ".join(l.split()))
    return out


def sane(text):
    """절점이 모두 [0, 1] 상자 안이고 자리가 겹치는 절점이 없다(원점 · 미초기화 좌표의 새 절점이면 절점 1 과 겹친다)."""
    ns = nodes_of(text or "")
    pos = [(round(x, 9), round(y, 9), round(z, 9)) for _, x, y, z in ns]
    inside = all(-1e-9 <= v <= 1 + 1e-9 for p in pos for v in p)
    return bool(ns) and inside and len(set(pos)) == len(pos), (len(ns), len(set(pos)), inside)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="undef_nodes_")
    try:
        for k, op in enumerate(OPS):
            name, _, _, kind, who = op
            npts, distinct = KINDS[kind][2], KINDS[kind][3]
            m, _ = deck(kind, missing=tuple(range(1, npts + 1)))
            rc, out, text = run_op(binary, root, "u1_%d" % k, op, m, None)
            want = "%s: 대상 요소가 정의되지 않은 절점 %d 개를 가리킨다(첫째 절점 1 · 요소 1)" % (who, distinct)
            check("U-1 ★절점 없는 덱 · %s → rc 1 · 「%s」 · flatten_includes · 출력 없음" % (name, want[:40]),
                  rc == 1 and want in out and "flatten_includes: true" in out and text is None, (rc, out[-400:]))
            m, _ = deck(kind, missing=(2,))
            rc, out, text = run_op(binary, root, "u2_%d" % k, op, m, None)
            want = "%s: 대상 요소가 정의되지 않은 절점 1 개를 가리킨다(첫째 절점 2 · 요소 1)" % who
            check("U-2 ★절점 2 만 없는 덱 · %s → rc 1 · 「절점 1 개 … 첫째 절점 2」 · 출력 없음" % name,
                  rc == 1 and want in out and text is None, (rc, out[-400:]))
            m, inc = deck(kind, inc=True)
            rc3, out3, text3 = run_op(binary, root, "u3_%d" % k, op, m, inc)
            rc, out, text = run_op(binary, root, "u4_%d" % k, op, m, inc, head="flatten_includes: true\n")
            ok, why = sane(text)
            check("U-4 같은 덱을 flatten_includes: true 로 · %s → rc 0 · 절점이 상자 안 · 겹침 없음" % name, rc == 0 and ok, (rc, why, out[-300:]))
            same = rc3 == 0 and text3 is not None and text is not None and elems_of(text3) == elems_of(text) and \
                   node_set(nodes_of(text3) + nodes_of(inc)) == node_set(nodes_of(text))
            check("U-3 ★절점이 인클루드에만 있는 덱(펼치지 않음) · %s → rc 0 · 펼친 산출과 요소 줄 · 절점(산출 + 인클루드)이 같다" % name,
                  same and "정의되지 않은 절점" not in out3, (rc3, out3[-400:]))
            m, _ = deck(kind)
            rc, out, text = run_op(binary, root, "u5_%d" % k, op, m, None)
            ok, why = sane(text)
            check("U-5 절점이 다 있는 덱 · %s → rc 0 · 절점이 상자 안 · 겹침 없음" % name, rc == 0 and ok, (rc, why, out[-300:]))
        chain = ("split → split", "assemble", OPS[0][2] + OPS[0][2], "hex", "split")
        rc, out, text = run_op(binary, root, "u6", chain, deck("hex")[0], None)
        ok, why = sane(text)
        check("U-6 같은 실행의 split → split(앞 op 이 더한 절점) → rc 0 · 요소 넷 · 겹침 없음",
              rc == 0 and ok and "PID 1: 1 → 4" in out, (rc, why, out[-300:]))
        frag = open(os.path.join(REPO, "examples", "extract-parts", "part2_include.k"), encoding="utf-8").read()
        for k, (name, ops, who) in enumerate((("refine", "  - type: refine\n    ratio: 2\n", "refine"),
                                              ("hex20", "  - type: hex20\n", "hex20"),
                                              ("split z", "  - type: split\n    divisions: 2\n    direction: z\n", "split"))):
            rc, out, text = run_op(binary, root, "u7_%d" % k, (name, "assemble", ops, "hex", who), frag, None)
            check("U-7 ★예제 조각 덱 part2_include.k · %s → rc 1 · 「%s: 대상 요소가 정의되지 않은 절점 8 개」 · 출력 없음" % (name, who),
                  rc == 1 and "%s: 대상 요소가 정의되지 않은 절점 8 개" % who in out and text is None, (rc, out[-400:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:700])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
