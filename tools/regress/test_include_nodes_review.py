#!/usr/bin/env python3
# 12차 RD 적대 검토 결정(Q1 ~ Q5 · D8)대로 인클루드 절점 · 겹친 번호 · 못 읽은 닫힘을 다루는지와 검토가 짚은 시험 구멍(mB1 · mB2 · mB3 · mB5)을 보는 회귀 시험
"""인클루드 절점 — 12차 RD 적대 검토 결정(2026-12-19 · 사용자 「모두 권고대로」).

왜 이 시험이 있나.

  B1 ~ B4(test_include_nodes.py)를 지은 판을 적대 검토가 다시 쟀다. 옮기는 op 은 못 찾은 · `*INCLUDE_TRANSFORM` · 폭이 다른 인클루드 안의
  절점을 원점으로 읽거나 건너뛰어 rc 0 으로 아무것도 안 옮긴 덱을 냈고, `*KEYWORD` 없는 인클루드를 I10 주 덱 아래에서 「폭이 다르다」 로
  건너뛰었으며, shellmap · load · boundary · rbe · cnrb2solid 는 주 덱에 없는 절점을 말없이 빠뜨렸고(rc 0), 겹친 번호를 읽는 op 여럿이 rc 0,
  formstrain 은 「Unhandled error: map::at」, cclip 은 글 없이 rc 1 이었다. 결정 문장(전체가 규격).
  Q1 (가) 옮기는 op(squeeze · bend · indent · warpage · fillet · update · applyfold · stackwrap)도 대상 요소 절점을 지금 자리로 못 찾으면 B2 까닭
         글로 rc 1 · 출력 없음.
  Q2 (가) `*KEYWORD` 없는 인클루드는 주 덱 폭을 물려받아 그 폭으로 절점을 읽는다(FlatDeck 와 한 규칙).
  Q3 (가) shellmap — 평면 덱 절점이 인클루드에 있으면 rc 1(B3 글 꼴).
  Q4 (가) 자리를 읽는 모든 op — curNodePos · getNodePosition 이 겹친 번호를 읽으면 표시하고 쓰기 앞에 rc 1(같은 파일을 두 번 인클루드한 꼴도
         겹침으로).
  Q5 (나) cnrb2solid · load · boundary · rbe — 대상 파트 요소의 절점이 주 덱에 없으면 rc 1(targetsReachable 꼴 · 이번 판).
  D8 cclip · formstrain 의 까닭 없는 rc 1 · map::at 을 정직한 글로.
  C1 ~ C4(사용자 「이번 판에 고침」) — disconnect · offset · wrap 앞에 새 절점 op 과 같은 관문 · tetremesh 는 shellmap 과 같은 글로 rc 1 ·
     stackwrap 글 꼬리는 단독 squeeze 처럼 · hfdamp selective 의 덱 칸 std::stoi 를 정직한 읽기 · 글로.

무엇을 보나(덱 — examples 의 덱을 「주 덱 요소 + 인클루드 절점」 으로 가른 꼴 · block.k 꼴은 test_include_nodes.make).
  R-1 ★Q1 못 찾은 · _TRANSFORM · 폭이 다른 인클루드 × assemble squeeze · indent · fillet · 단독 applyfold · update → rc 1 · 「<op>: 대상 요소가
      정의되지 않은 절점」 + 까닭 · 출력 없음 / 단독 squeeze(절점 절반이 못 찾은 인클루드) → rc 1 · 같은 꼴 글
  R-2 ★Q2 I10 주 덱 + `*KEYWORD` 없는 I10 인클루드 → split rc 0 · 절점이 주 덱에 있는 덱의 산출과 같다
      mB1 `*INCLUDE +` 의 LONG 절점 → split rc 0 · 표준 폭 인클루드의 산출과 같다(2026-12-23 — 예전엔 「폭을 바꿔 읽지 않는다」 rc 1)
  R-3 ★Q3 shellmap 평면 덱의 절점이 인클루드 → rc 1 · 「shellmap: 옮길 절점 N 개가 인클루드 「…」 안에 정의돼 있다」 · 출력 없음
  R-4 ★Q4 같은 파일 두 번 인클루드 → split rc 1 「… 둘 다 정의돼 있다」 / 겹친 번호를 읽는 indent · formstrain · boundary · contact detect ·
      cnrb2solid · extract_surface · 단독 squeeze · shellmap · cclip → rc 1 「<op>: 절점 N 이 주 덱과 인클루드 「…」 에 둘 다 정의돼 있다」 · 출력 없음
      mB2 stackwrap 평행이동이 옮긴 고아 절점이 주 덱과 인클루드에 겹친다 → rc 1 · 같은 글(B3 글 아님)
  R-5 ★Q5 load · boundary · rbe · cnrb2solid(단독 · assemble)의 대상 절점이 인클루드 → rc 1 · 까닭 글 · 출력 없음 / load 를 flatten_includes:
      true 로 → rc 0
  R-6 ★D8 formstrain → rc 1 · 까닭 글(map::at 아님) / cclip deck → rc 1 · 까닭 글(예전엔 글 없음)
  R-7 mB3 stackwrap 평면 적층의 절점 절반이 인클루드 → rc 1 · 「stackwrap: 옮길 절점 N 개가 인클루드」 · 출력 없음(예전 rc 0 찢긴 덱)
  R-8 mB5 인클루드 중첩이 깊이 상한을 넘어 절점을 못 읽음 → split rc 1 · 「인클루드 깊이 상한에 걸려 더 따라가지 않았다」
  R-9 ★C1 disconnect · offset · wrap 의 절점이 못 찾은 인클루드 안 → rc 1 · B2 까닭 글(예전 rc 0 — 원점 새 절점 · 틀린 층 · 틀린 응력)
  R-10 ★C2 tetremesh 주 덱 요소의 절점이 인클루드 → rc 1 · shellmap 과 같은 틀의 글 — 꼬리는 제 키를 먼저 + strip · 「그 절점을 싣지 못한다」(12-20 결정)
  R-11 ★C4 hfdamp selective — *PART 카드의 매개변수 참조는 「정수로 읽지 못했다」 rc 1 · 한 블록의 파트 여럿은 rc 0(예전 둘 다 「Unhandled error: stoi」)
       ★RD-1(12-20) 옵션 꼴(_CONTACT · _PRINT · _FIELD · _CONTACT_FIELD · _INERTIA IRCS 0 · 1 · _REPOSITION_PRINT 빈 옵션 카드)의 파트를 다 고른다
       ★RD-Q2(12-20) 층 MID 꼴(_STACKED_ELEMENTS · _COMPOSITE)만 있으면 rc 1 · 다른 파트를 고르면 경고
  R-12 RD-2(12-20) 인클루드 폭 물려받기 임시 사본 — O_EXCL · 0600(strace 가 있을 때) · TMPDIR 에 남지 않는다
  R-7 의 ★C3 — stackwrap 의 B3 · B2 글 꼬리는 「닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」
  시작 판(bdc1db0e)에서 ★ 는 빨강. mB 항(넷)은 그 판도 초록이다 — 검토가 짚은 살아남은 변이(mB1 · mB2 · mB3 · mB5)를 잡으려고 둔다.

usage: test_include_nodes_review.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
import test_include_nodes as tin  # noqa: E402  block.k 를 가른 꼴(make) · 실행(run) — 같은 덱 · 같은 설정

FAILS, OKS = [], []
INC = "nodes_inc.k"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-112s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def errs(out):
    """[ERROR] 줄만 — 까닭 글은 거절 글에서 본다(「못 본 인클루드: …」 경고 줄에도 같은 낱말이 난다)."""
    return "\n".join(l for l in out.split("\n") if "[ERROR]" in l)


def read(p):
    return open(p, encoding="utf-8", errors="replace").read()


def put(p, text):
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def kwline(L):
    return next((l for l in L if l.upper().startswith("*KEYWORD")), "*KEYWORD")


def split_all(text):
    """모든 *NODE 블록을 인클루드(주 덱의 *KEYWORD 줄을 단다)로 — 첫 *NODE 자리에 *INCLUDE."""
    L = text.replace("\r", "").split("\n")
    main, inc, placed, i = [], [kwline(L)], False, 0
    while i < len(L):
        l = L[i]
        if l.startswith("*") and l.split()[0].upper() == "*NODE":
            j = i + 1
            while j < len(L) and not L[j].startswith("*"):
                j += 1
            inc += L[i:j]
            if not placed:
                main += ["*INCLUDE", INC]
                placed = True
            i = j
            continue
        main.append(l)
        i += 1
    return "\n".join(main), "\n".join(inc + ["*END", ""])


def split_half(text):
    """첫 *NODE 블록의 뒤 절반을 인클루드로 — 그 블록 끝에 *INCLUDE."""
    L = text.replace("\r", "").split("\n")
    i = next(k for k, l in enumerate(L) if l.startswith("*") and l.split()[0].upper() == "*NODE")
    j = next((k for k in range(i + 1, len(L)) if L[k].startswith("*")), len(L))
    data = [k for k in range(i + 1, j) if L[k].strip() and not L[k].startswith("$")]
    h = data[len(data) // 2]
    inc = [kwline(L), L[i]] + L[h:j] + ["*END", ""]
    return "\n".join(L[:h] + ["*INCLUDE", INC] + L[j:]), "\n".join(inc)


def node_rows(text, n=20):
    """첫 *NODE 블록의 앞 n 절점 (번호, x, y, z)."""
    L = text.replace("\r", "").split("\n")
    i = next(k for k, l in enumerate(L) if l.startswith("*") and l.split()[0].upper() == "*NODE")
    out = []
    for l in L[i + 1:]:
        if l.startswith("*") or len(out) >= n:
            break
        if not l.strip() or l.startswith("$"):
            continue
        t = [x for x in re.split(r"[,\s]+", l.strip()) if x]
        out.append((int(t[0]), float(t[1]), float(t[2]), float(t[3])))
    return out


def dup_first(text, n=20):
    """앞 n 절점을 z + 100 으로 다시 정의한 인클루드(쉼표 꼴 — 폭과 무관)를 첫 *NODE 앞에 넣는다."""
    L = text.replace("\r", "").split("\n")
    rows = node_rows(text, n)
    i = next(k for k, l in enumerate(L) if l.startswith("*") and l.split()[0].upper() == "*NODE")
    inc = [kwline(L), "*NODE"] + ["%d, %.6f, %.6f, %.6f" % (a, x, y, z + 100.0) for a, x, y, z in rows] + ["*END", ""]
    return "\n".join(L[:i] + ["*INCLUDE", INC] + L[i:]), "\n".join(inc)


def prep(root, name, src, deck, how="split"):
    d = os.path.join(root, name)
    shutil.copytree(os.path.join(REPO, "examples", src), d)
    path = os.path.join(d, deck)
    if how is not None:
        m, inc = {"split": split_all, "half": split_half, "dup": dup_first, "missing": split_all}[how](read(path))
        if how == "missing":   # 인클루드 이름이 가리키는 파일이 없다 — 절점은 어디에도 없다
            m = m.replace("*INCLUDE\n" + INC, "*INCLUDE\nnodes_missing.k")
            inc = None
        put(path, m)
        if inc is not None:
            put(os.path.join(d, INC), inc)
    return d


def sh(binary, d, *args):
    before = set(os.listdir(d))
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    made = sorted(f for f in set(os.listdir(d)) - before if f.endswith((".k", ".dynain", ".key")))
    return p.returncode, p.stdout + p.stderr, made


def nodes_w(text, w):
    """폭 w(8 · 10)의 고정 칸 *NODE 줄 — (번호, x, y, z) 반올림."""
    out, on = [], False
    for l in (text or "").split("\n"):
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
            continue
        if on and l.strip() and not l.startswith("$"):
            out.append((int(l[0:w]), round(float(l[w:w + 16]), 5), round(float(l[w + 16:w + 32]), 5), round(float(l[w + 32:w + 48]), 5)))
    return out


def i10_decks(root):
    """I10 주 덱 3x3x2 육면체(절점이 주 덱에 · 절점이 `*KEYWORD` 없는 I10 인클루드에) — 검토 탐침 fmt.py 의 i10_nokw 꼴."""
    nx, ny, nz = 3, 3, 2
    nodes, nid = [], 0
    for k in range(nz + 1):
        for j in range(ny + 1):
            for i in range(nx + 1):
                nid += 1
                nodes.append("%10d%16.8f%16.8f%16.8f" % (nid, i * 1.0 + 0.123456, j * 1.0 - 0.5, k * 0.5 + 0.25))

    def N(i, j, k):
        return 1 + i + j * (nx + 1) + k * (nx + 1) * (ny + 1)
    elems, e = ["*ELEMENT_SOLID"], 0
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                e += 1
                ns = [N(i, j, k), N(i + 1, j, k), N(i + 1, j + 1, k), N(i, j + 1, k),
                      N(i, j, k + 1), N(i + 1, j, k + 1), N(i + 1, j + 1, k + 1), N(i, j + 1, k + 1)]
                elems.append("%10d%10d" % (e, 1) + "".join("%10d" % x for x in ns))
    rest = ["*PART", "blk", "%10d" % 1 * 3, "*SECTION_SOLID", "%10d" % 1 * 2,
            "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85e-9", "210000.", "0.3")]
    od, idr = os.path.join(root, "i10", "orig"), os.path.join(root, "i10", "incl")
    os.makedirs(od)
    os.makedirs(idr)
    put(os.path.join(od, "main.k"), "\n".join(["*KEYWORD I10=Y", "*NODE"] + nodes + elems + rest + ["*END", ""]))
    put(os.path.join(idr, "main.k"), "\n".join(["*KEYWORD I10=Y", "*INCLUDE", INC] + elems + rest + ["*END", ""]))
    put(os.path.join(idr, INC), "\n".join(["*NODE"] + nodes + [""]))
    return od, idr, [(int(l[0:10]), round(float(l[10:26]), 5), round(float(l[26:42]), 5), round(float(l[42:58]), 5)) for l in nodes]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="incl_review_")
    try:
        print("[R-1 Q1 옮기는 op · 읽지 못한 닫힘 — rc 1 · B2 까닭]")
        for name, want in (("missing", "인클루드 「nodes_missing.k」 를 찾지 못했다"),
                           ("transform", "`*INCLUDE_TRANSFORM` 「nodes.k」 는 따라가지 않는다"),
                           ("width", "는 폭이 주 덱과 달라 읽지 않는다")):
            d, _ = tin.make(root, name)
            for label, cmd, body, who in tin.MOVE_OPS:
                rc, out, text = tin.run(binary, d, cmd, body)
                check("R-1 ★%s · %s → rc 1 · 「%s: 대상 요소가 정의되지 않은 절점」 · 「%s」 · 출력 없음" % (name, label, who, want),
                      rc == 1 and "%s: 대상 요소가 정의되지 않은 절점" % who in out and want in errs(out) and text is None, (rc, out[-400:]))
        d, _ = tin.make(root, "missing")
        g = "groups:\n  - parts: [1]\n    angle: 10\n    axis: [0, 0, 1]\n    pivot: [0, 0, 0]\n"
        rc, out, text = tin.run(binary, d, "applyfold", "", extra={"g.yaml": g})
        check("R-1 ★missing · 단독 applyfold → rc 1 · 「applyfold: 대상 요소가 정의되지 않은 절점」 · 출력 없음",
              rc == 1 and "applyfold: 대상 요소가 정의되지 않은 절점" in out and "nodes_missing.k" in errs(out) and text is None, (rc, out[-400:]))
        rc, out, text = tin.run(binary, d, "update", "dynain: dyn.k\n", extra={"dyn.k": "\n".join(["*KEYWORD"] + tin.NODE + ["*END"])})
        check("R-1 ★missing · 단독 update → rc 1 · 「update: 대상 요소가 정의되지 않은 절점」 · 출력 없음",
              rc == 1 and "update: 대상 요소가 정의되지 않은 절점" in out and "nodes_missing.k" in errs(out) and text is None, (rc, out[-400:]))
        dh = os.path.join(root, "half_missing")
        h = len(tin.NODE) // 2
        tin.write(os.path.join(dh, "main.k"), ["*KEYWORD"] + tin.NODE[:h] + ["*INCLUDE", "nodes_missing.k"] + tin.ELEM + tin.REST + ["*END"])
        put(os.path.join(dh, "sq.yaml"), "parts:\n  - pid: 1\n    eps_z: -0.1\n")
        rc, out, made = sh(binary, dh, "squeeze", "main.k", "sq.yaml", "sq_out")
        check("R-1 ★단독 squeeze(절점 절반이 못 찾은 인클루드) → rc 1 · 「squeeze: 대상 요소가 정의되지 않은 절점」 · 까닭 · 출력 없음(예전 rc 0)",
              rc == 1 and "squeeze: 대상 요소가 정의되지 않은 절점" in out and "인클루드 「nodes_missing.k」 를 찾지 못했다" in errs(out) and not made,
              (rc, made, out[-400:]))

        print("[R-2 Q2 `*KEYWORD` 없는 인클루드는 주 덱 폭 · mB1 `*INCLUDE ±`]")
        od, idr, inc_nodes = i10_decks(root)
        body = "  - type: split\n    target_pid: 1\n    divisions: 2\n    direction: z\n"
        for dd in (od, idr):
            put(os.path.join(dd, "c.yaml"), "base_model: main.k\noutput: o\noperations:\n" + body)
        rco, outo, _ = sh(binary, od, "assemble", "c.yaml")
        rci, outi, _ = sh(binary, idr, "assemble", "c.yaml")
        to = read(os.path.join(od, "o.k")) if rco == 0 else ""
        ti = read(os.path.join(idr, "o.k")) if rci == 0 else ""
        check("R-2 ★I10 주 덱 + `*KEYWORD` 없는 I10 인클루드 · split → rc 0 · 산출 절점 + 인클루드 절점이 주 덱에 절점이 있는 덱의 산출과 같다",
              rco == 0 and rci == 0 and tin.elems_of(to) == tin.elems_of(ti) and sorted(nodes_w(ti, 10) + inc_nodes) == sorted(nodes_w(to, 10)),
              (rco, rci, outi[-400:]))
        dp = os.path.join(root, "plus")
        got = []
        for card, inc in (("*INCLUDE +", tin.long_nodes()[1:]), ("*INCLUDE", tin.NODE)):
            tin.write(os.path.join(dp, "nodes.k"), inc)
            tin.write(os.path.join(dp, "main.k"), ["*KEYWORD", card, "nodes.k"] + tin.ELEM + tin.REST + ["*END"])
            got.append(tin.run(binary, dp, "assemble", body))
        check("R-2 mB1 `*INCLUDE +` 의 LONG 절점 · split → rc 0 · 산출이 표준 폭 인클루드와 같다",
              got[0][0] == got[1][0] == 0 and got[0][2] and got[0][2].replace("*INCLUDE +", "*INCLUDE") == got[1][2], (got[0][0], got[0][1][-400:]))

        print("[R-3 Q3 shellmap — 평면 덱 절점이 인클루드]")
        d = prep(root, "shellmap", "shellmap_arc", "arc_flat.k")
        rc, out, made = sh(binary, d, "shellmap", "arc_shell.k", "arc_flat.k", "out.k")
        check("R-3 ★shellmap · 평면 덱 절점이 모두 인클루드 → rc 1 · 「shellmap: 옮길 절점 N 개가 인클루드 「nodes_inc.k」 안에 정의돼 있다」 · 출력 없음",
              rc == 1 and "shellmap: 옮길 절점 " in out and "인클루드 「nodes_inc.k」 안에 정의돼 있다" in out and not made, (rc, made, out[-400:]))
        d = prep(root, "shellmap_plain", "shellmap_arc", "arc_flat.k", how=None)
        rc, out, made = sh(binary, d, "shellmap", "arc_shell.k", "arc_flat.k", "out.k")
        check("R-3 대조 — 인클루드 없는 평면 덱 → rc 0 · 산출", rc == 0 and "out.k" in made, (rc, made, out[-300:]))

        print("[R-4 Q4 겹친 번호를 읽는 op — rc 1]")
        dt = os.path.join(root, "twice")
        tin.write(os.path.join(dt, "nodes.k"), ["*KEYWORD"] + tin.NODE + ["*END"])
        tin.write(os.path.join(dt, "main.k"), ["*KEYWORD", "*INCLUDE", "nodes.k", "*INCLUDE", "nodes.k"] + tin.ELEM + tin.REST + ["*END"])
        rc, out, text = tin.run(binary, dt, "assemble", body)
        check("R-4 ★같은 파일을 두 번 인클루드 · split → rc 1 · 「split: 절점 1 이 인클루드 「…」 와 「…」 에 둘 다 정의돼 있다」 · 출력 없음",
              rc == 1 and "split: 절점 1 이 인클루드 「" in out and "와 「" in out and "둘 다 정의돼 있다" in out and text is None, (rc, out[-400:]))
        d, _ = tin.make(root, "dup_main")
        rc, out, text = tin.run(binary, d, "assemble", tin.INDENT)
        check("R-4 ★주 덱과 인클루드에 겹친 절점 · indent → rc 1 · 「indent: 절점 1 이 주 덱과 인클루드 「…」 에 둘 다 정의돼 있다」",
              rc == 1 and "indent: 절점 1 이 주 덱과 인클루드 「" in out and "둘 다 정의돼 있다(겹친 20 개)" in out and text is None, (rc, out[-400:]))
        reads = (
            ("formstrain", "formstrain", "bent_shell.k", ["assemble", "c.yaml"],
             "base_model: bent_shell.k\noutput: out\noperations:\n  - type: formstrain\n", "formstrain"),
            ("boundary", "load", "mesh.k", ["boundary", "c.yaml"],
             "model: mesh.k\noutput: out.k\nboundaries:\n  - part: 9\n    dof: all\n    direction: [0, 0, -1]\n    select: direction\n"
             "    angle: 45.0\n", "boundary"),
            ("contact detect", "load", "mesh.k", ["contact", "c.yaml"],
             "model: mesh.k\noutput: out.k\ncontacts:\n  - action: detect\n    scope: all\n    tolerance: 0.1\n    auto_create: true\n"
             "    contact_type: auto\n", "contact"),
            ("cnrb2solid", "cnrb2solid", "bolt_simple.k", ["cnrb2solid", "c.yaml"],
             read(os.path.join(REPO, "examples", "cnrb2solid", "basic.yaml")).replace("output: bolt_simple_solid.k", "output: out.k"), "cnrb2solid"),
            ("extract_surface", "iga", "block_2x2x1.k", ["assemble", "c.yaml"],   # 지금 자리(curNodePos)로 읽는 op — 쓰기 앞 관문이 막는다
             "base_model: block_2x2x1.k\noutput: out\noperations:\n  - type: extract_surface\n    target_pid: 2\n    face: top\n"
             "    output_pid: 101\n    thickness: 0.5\n", "extract_surface"),
        )
        for label, src, deck, args, yaml, who in reads:
            d = prep(root, "dup_" + label.replace(" ", "_"), src, deck, how="dup")
            put(os.path.join(d, "c.yaml"), yaml)
            rc, out, made = sh(binary, d, *args)
            check("R-4 ★겹친 절점(앞 20) · %s → rc 1 · 「%s: 절점 N 이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다」 · 출력 없음" % (label, who),
                  rc == 1 and "%s: 절점 " % who in out and "이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다" in out and not made,
                  (rc, made, out[-400:]))
        # 단독 op(주 덱만 읽고 쓴다) — squeeze · shellmap · cclip 도 겹친 번호면 같은 글
        d, _ = tin.make(os.path.join(root, "sa"), "dup_main")   # block.k 앞 20 절점을 z + 100 으로 다시 정의한 주 덱 앞 *NODE
        put(os.path.join(d, "sq.yaml"), "parts:\n  - pid: 1\n    eps_z: -0.1\n")
        rc, out, made = sh(binary, d, "squeeze", "main.k", "sq.yaml", "sq_out")
        check("R-4 ★겹친 절점 · 단독 squeeze → rc 1 · 「squeeze: 절점 1 이 주 덱과 인클루드 「nodes.k」 에 둘 다 정의돼 있다(겹친 20 개)」 · 출력 없음",
              rc == 1 and "squeeze: 절점 1 이 주 덱과 인클루드 「" in out and "둘 다 정의돼 있다(겹친 20 개)" in out and not made, (rc, made, out[-400:]))
        d = prep(root, "dup_shellmap", "shellmap_arc", "arc_flat.k", how="dup")
        rc, out, made = sh(binary, d, "shellmap", "arc_shell.k", "arc_flat.k", "out.k")
        check("R-4 ★겹친 절점(앞 20) · shellmap → rc 1 · 「shellmap: 절점 N 이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다」 · 출력 없음",
              rc == 1 and "shellmap: 절점 " in out and "이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다" in out and not made, (rc, made, out[-400:]))
        d = os.path.join(root, "dup_cclip")
        shutil.copytree(os.path.join(REPO, "examples", "cclip"), d)
        if sh(binary, d, "generate", "box", "gen_board.yaml")[0] == 0:
            m, inc = dup_first(read(os.path.join(d, "clip_board.k")))
            put(os.path.join(d, "clip_board.k"), m)
            put(os.path.join(d, INC), inc)
            rc, out, made = sh(binary, d, "cclip", "cclip_deck.yaml")
            check("R-4 ★겹친 절점(앞 20) · cclip deck → rc 1 · 「cclip: 절점 N 이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다」 · 출력 없음",
                  rc == 1 and "cclip: 절점 " in out and "이 주 덱과 인클루드 「nodes_inc.k」 에 둘 다 정의돼 있다" in out and not made, (rc, made, out[-400:]))
        # mB2 — 평행이동은 요소가 안 가리키는 절점도 옮긴다. 그 절점이 주 덱과 인클루드에 겹치면 쓰기 앞 관문이 겹침 글로 막는다
        d = prep(root, "stackwrap_orphan", "stackwrap", "flat_stack.k", how=None)
        L = read(os.path.join(d, "flat_stack.k")).replace("\r", "").split("\n")
        top = max(a for a, *_ in node_rows("\n".join(L), 10 ** 6))
        i = next(k for k, l in enumerate(L) if l.startswith("*") and l.split()[0].upper() == "*NODE")
        L = L[:i] + ["*INCLUDE", INC, L[i]] + ["%d, 0.5, 0.5, 9.0" % (top + 1)] + L[i + 1:]
        put(os.path.join(d, "flat_stack.k"), "\n".join(L))
        put(os.path.join(d, INC), "\n".join(["*KEYWORD", "*NODE", "%d, 0.5, 0.5, 19.0" % (top + 1), "*END", ""]))
        rc, out, made = sh(binary, d, "stackwrap", "stackwrap.yaml")
        check("R-4 mB2 stackwrap · 요소가 안 가리키는 절점 %d 이 주 덱과 인클루드에 겹친다 → rc 1 · 「stackwrap: 절점 %d 이 주 덱과 인클루드 … 둘 다」 · 출력 없음"
              % (top + 1, top + 1),
              rc == 1 and "stackwrap: 절점 %d 이 주 덱과 인클루드 「" % (top + 1) in out and "둘 다 정의돼 있다(겹친 1 개)" in out and not made,
              (rc, made, out[-400:]))

        print("[R-5 Q5 load · boundary · rbe · cnrb2solid — 대상 절점이 주 덱에 없다]")
        q5 = (
            ("load", "load", "mesh.k", ["load", "c.yaml"],
             "model: mesh.k\noutput: out.k\nloads:\n  - part: 10\n    mode: pressure\n    value: 1.0\n    direction: [0, 0, 1]\n"
             "    select: direction\n    angle: 45.0\n    curve:\n      - [0.0, 0.0]\n      - [0.001, 1.0]\n",
             "load: PID 10 의 요소가 가리키는 절점 "),
            ("boundary", "load", "mesh.k", ["boundary", "c.yaml"], reads[1][4], "boundary: PID 9 의 요소가 가리키는 절점 "),
            ("rbe", "load", "mesh.k", ["rbe", "c.yaml"],
             "model: mesh.k\noutput: out.k\nrbe:\n  - part: 9\n    select: direction\n    direction: [0, 0, -1]\n    angle: 45.0\n"
             "    type: rbe2\n    mode: spider\n", "rbe: PID 9 의 요소가 가리키는 절점 "),
            ("cnrb2solid", "cnrb2solid", "bolt_simple.k", ["cnrb2solid", "c.yaml"], reads[3][4], "[cnrb2solid] CNRB PID 200 의 절점 "),
            ("cnrb2solid assemble", "cnrb2solid", "bolt_simple.k", ["assemble", "assemble_bolts.yaml"], None,
             "[cnrb2solid] CNRB PID 200 의 절점 "),
        )
        for label, src, deck, args, yaml, want in q5:
            d = prep(root, "q5_" + label.replace(" ", "_"), src, deck)
            if yaml is not None:
                put(os.path.join(d, "c.yaml"), yaml)
            rc, out, made = sh(binary, d, *args)
            check("R-5 ★%s · 대상 절점이 모두 인클루드 → rc 1 · 「%s… 주 덱에 없다」 · 출력 없음" % (label, want),
                  rc == 1 and want in out and "주 덱에 없다" in out and "flatten_includes: true" in out and not made, (rc, made, out[-400:]))
        d = os.path.join(root, "q5_load")
        if os.path.exists(os.path.join(d, "out.k")):
            os.remove(os.path.join(d, "out.k"))   # 시작 판은 위 실행이 rc 0 으로 썼다
        put(os.path.join(d, "c.yaml"), "flatten_includes: true\n" + q5[0][4])
        rc, out, made = sh(binary, d, "load", "c.yaml")
        check("R-5 대조 — load · flatten_includes: true → rc 0 · 산출", rc == 0 and "out.k" in made, (rc, made, out[-300:]))

        print("[R-6 D8 formstrain · cclip — 정직한 글]")
        d = prep(root, "d8_formstrain", "formstrain", "bent_shell.k")
        put(os.path.join(d, "c.yaml"), reads[0][4])
        rc, out, made = sh(binary, d, "assemble", "c.yaml")
        check("R-6 ★formstrain · 셸 절점이 모두 인클루드 → rc 1 · 「formstrain: PID 1 의 요소가 가리키는 절점 … 주 덱에 없다」(map::at 아님)",
              rc == 1 and "formstrain: PID 1 의 요소가 가리키는 절점 " in out and "곡률" in out and "map::at" not in out and not made,
              (rc, made, out[-400:]))
        d = os.path.join(root, "d8_cclip")
        shutil.copytree(os.path.join(REPO, "examples", "cclip"), d)
        rc0, out0, _ = sh(binary, d, "generate", "box", "gen_board.yaml")
        if check("R-6   └ cclip 예제 덱 짓기(generate box) rc 0", rc0 == 0 and os.path.exists(os.path.join(d, "clip_board.k")), out0[-300:]):
            m, inc = split_all(read(os.path.join(d, "clip_board.k")))
            put(os.path.join(d, "clip_board.k"), m)
            put(os.path.join(d, INC), inc)
            rc, out, made = sh(binary, d, "cclip", "cclip_deck.yaml")
            check("R-6 ★cclip deck · 클립 절점이 모두 인클루드 → rc 1 · 「[cclip] pid 2 의 요소가 가리키는 절점 … 주 덱에 없다」(예전엔 글 없이 rc 1)",
                  rc == 1 and "[cclip] pid 2 의 요소가 가리키는 절점 " in out and "flatten_includes: true" in out and not made, (rc, made, out[-400:]))

        print("[R-7 mB3 stackwrap 평행이동 — 인클루드 절점]")
        d = prep(root, "stackwrap_incl", "stackwrap", "flat_stack.k", how="half")
        rc, out, made = sh(binary, d, "stackwrap", "stackwrap.yaml")
        check("R-7 mB3 stackwrap · 평면 적층 절점 절반이 인클루드 → rc 1 · 「stackwrap: 옮길 절점 N 개가 인클루드 「nodes_inc.k」 안에」 · 출력 없음",
              rc == 1 and "stackwrap: 옮길 절점 " in out and "인클루드 「nodes_inc.k」 안에 정의돼 있다" in out and not made, (rc, made, out[-400:]))
        check("R-7 ★C3 stackwrap 의 B3 글 꼬리는 「닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」(이 op 엔 키가 없다)",
              "닫힘을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)" in errs(out) and "로 펼쳐 돌리십시오" not in errs(out), out[-400:])
        d = prep(root, "stackwrap_undef", "stackwrap", "flat_stack.k", how=None)   # 인클루드 없이 정의되지 않은 절점(*NODE 한 줄을 뺀다)
        L = read(os.path.join(d, "flat_stack.k")).replace("\r", "").split("\n")
        i = next(k for k, l in enumerate(L) if l.startswith("*") and l.split()[0].upper() == "*NODE")
        j = next(k for k in range(i + 1, len(L)) if L[k].strip() and not L[k].startswith("$"))
        put(os.path.join(d, "flat_stack.k"), "\n".join(L[:j] + L[j + 1:]))
        rc, out, made = sh(binary, d, "stackwrap", "stackwrap.yaml")
        check("R-7 ★C3 stackwrap · 정의되지 않은 절점(인클루드 없음) → rc 1 · B2 글 꼬리 「…을 펼친 한 파일을 주십시오(strip 의 flatten_includes: true 로 펼친다)」",
              rc == 1 and "stackwrap: 대상 요소가 정의되지 않은 절점 " in out and "(strip 의 flatten_includes: true 로 펼친다)" in errs(out)
              and "로 돌려라" not in errs(out) and not made, (rc, made, out[-400:]))

        print("[R-9 C1 disconnect · offset · wrap — 못 읽은 닫힘이면 rc 1 · B2 까닭]")
        c1 = (
            ("disconnect", "disconnect", "two_hex.k", ["assemble", "c.yaml"],
             "base_model: two_hex.k\noutput: out\noperations:\n  - type: disconnect\n    mode: full\n    target_pid: 0\n", "새 절점의 자리"),
            ("offset", "arc30", "arc30_flat.k", ["assemble", "c.yaml"],
             "base_model: arc30_flat.k\noutput: out\noperations:\n  - type: offset\n    source_pid: 1\n    element_type: solid\n    thickness: 1.0\n"
             "    num_layers: 1\n    offset_direction: +z\n    connection_mode: tied\n    new_pid: 10\n    material_card: |\n      *MAT_ELASTIC\n"
             "      $#     mid        ro         e        pr\n          9001       2.0     12000      0.25\n", "새 절점의 자리"),
            ("wrap", "wrap", "cylinder_2layer.k", ["wrap", "c.yaml"],
             "model: cylinder_2layer.k\noutput: out\nmaterial:\n  E: 210000.0\n  nu: 0.3\ntarget_pid: [1, 2]\naxis: z\ntension: 100.0\n", "초기 응력을 셈할 자리"),
        )
        for label, src, deck, args, yaml, what in c1:
            for how, want in (("missing", "인클루드 「nodes_missing.k」 를 찾지 못했다"), ("half", None)):
                d = prep(root, "c1_%s_%s" % (label, how), src, deck, how=how)
                put(os.path.join(d, "c.yaml"), yaml)
                rc, out, made = sh(binary, d, *args)
                if want:
                    check("R-9 ★C1 %s · 절점이 못 찾은 인클루드 안 → rc 1 · 「%s: 대상 요소가 정의되지 않은 절점 … — %s — %s를 짐작하지 않는다」 · 출력 없음"
                          % (label, label, want, what),
                          rc == 1 and "%s: 대상 요소가 정의되지 않은 절점 " % label in out and want in errs(out) and what + "를 짐작하지 않는다" in errs(out)
                          and not made, (rc, made, out[-400:]))
                else:
                    check("R-9 C1 대조 — %s · 절점 절반이 읽히는 인클루드 → 관문에 걸리지 않는다" % label,
                          "대상 요소가 정의되지 않은 절점" not in out, (rc, out[-400:]))

        print("[R-10 C2 tetremesh — 주 덱 요소의 절점이 인클루드]")
        d = os.path.join(root, "c2_tet")
        os.makedirs(d)
        if sh(binary, d, "generate", "arc", "demo")[0] == 0 and os.path.exists(os.path.join(d, "demo_flat_tet.k")):
            m, inc = split_half(read(os.path.join(d, "demo_flat_tet.k")))
            put(os.path.join(d, "demo_flat_tet.k"), m)
            put(os.path.join(d, INC), inc)
            put(os.path.join(d, "t.yaml"), "model: demo_flat_tet.k\noutput: out.k\nbackend: localimprove\ntarget_pids: [1]\n")
            rc, out, made = sh(binary, d, "tetremesh", "t.yaml")
            check("R-10 ★C2 tetremesh · 절점 절반이 인클루드 → rc 1 · 「tetremesh: 절점 N 개가 인클루드 「nodes_inc.k」 안에 정의돼 있다 … 그 절점을 "
                  "싣지 못한다 · 이 op 의 flatten_includes: true 로 펼치거나 strip 의 flatten_includes: true 로 펼친 한 파일을 주십시오」 · 출력 없음"
                  "(예전 rc 0 · 산출에 그 절점이 없었다 · 12-20 결정 — 제 키를 먼저 · 「옮길 절점」 말은 이 op 에 안 맞다)",
                  rc == 1 and "tetremesh: 절점 " in out and "인클루드 「nodes_inc.k」 안에 정의돼 있다" in out
                  and "그 절점을 싣지 못한다 · 이 op 의 flatten_includes: true 로 펼치거나 strip 의 flatten_includes: true 로 펼친 한 파일을 주십시오" in errs(out)
                  and "옮길 절점" not in errs(out) and not made, (rc, made, out[-400:]))
            put(os.path.join(d, "f.yaml"), "model: demo_flat_tet.k\noutput: out.k\nbackend: localimprove\ntarget_pids: [1]\nflatten_includes: true\n")
            rc, out, made = sh(binary, d, "tetremesh", "f.yaml")
            check("R-10 대조 — tetremesh · flatten_includes: true → 관문에 걸리지 않는다", "인클루드 「" not in errs(out), (rc, out[-300:]))
        else:
            check("R-10   └ generate arc demo 로 사면체 덱을 짓는다", False, "generate 실패")

        print("[R-11 C4 hfdamp selective — 덱 칸을 정직하게 읽는다]")
        for deck, want_rc, want in (("examples/iga/iga_single_result.k", 1, "*PART 카드 1 장의 PID · SECID · MID 를 정수로 읽지 못했다"),
                                    ("examples/extract-parts/assembly.k", 0, None)):
            d = os.path.join(root, "c4_" + os.path.basename(deck))
            os.makedirs(d)
            put(os.path.join(d, "h.yaml"), "model: %s\noutput: o.k\nmode: selective\ndt_target: 3.0e-8\n" % os.path.join(REPO, deck))
            rc, out, made = sh(binary, d, "hfdamp", "h.yaml")
            if want:
                check("R-11 ★C4 hfdamp selective · %s(*PART 카드가 매개변수 참조 &id) → rc 1 · 「%s」(예전 「Unhandled error: stoi」)" % (deck, want),
                      rc == 1 and want in out and "*PARAMETER 참조는 풀지 않는다" in out and "stoi" not in out and not made, (rc, out[-400:]))
            else:
                check("R-11 ★C4 hfdamp selective · %s(한 *PART 블록에 파트 여럿) → rc 0 · 산출(예전 「Unhandled error: stoi」 — 둘째 파트의 제목을 "
                      "카드로 읽었다)" % deck, rc == 0 and "o.k" in made and "stoi" not in out, (rc, made, out[-400:]))

        # 한 *PART 블록의 파트 둘(둘째 파트의 빈 제목 줄도 제목 · 그 재질도 안다) · 재질을 정하지 않는 *PART_MODES(제목 줄 없음 · 파일 이름 줄)는 읽지 않는다
        dm = os.path.join(root, "c4_multipart")
        e2 = ["*ELEMENT_SOLID"] + ["%8d%8d%s" % (int(l[:8]) + 100000, 2, l[16:]) for l in tin.ELEM[1:] if l.strip() and not l.startswith("$")]
        tin.write(os.path.join(dm, "m.k"), ["*KEYWORD"] + tin.NODE + tin.ELEM + e2 + tin.REST[:6] +
                  ["*PART", "P1", "%10d%10d%10d" % (1, 1, 1), "", "%10d%10d%10d" % (2, 1, 1),   # 둘째 파트의 제목은 빈 줄
                   "*PART_MODES", "$      PID      NMFB      FORM", "%10d%10d%10d" % (1, 10, 3), "/no/such/d3mode", "%10d%10d%10.4f" % (1, 10, 0.02),
                   "*END"])
        put(os.path.join(dm, "h.yaml"), "model: m.k\noutput: o.k\nmode: selective\ndt_target: 1.0e-5\n")
        rc, out, made = sh(binary, dm, "hfdamp", "h.yaml")
        check("R-11 ★C4 hfdamp selective · 한 *PART 블록의 파트 둘(둘째 제목은 빈 줄) + *PART_MODES → rc 0 · 「2 part(s) targeted」 · 「읽지 못했다」 없음(예전 「Unhandled error: stoi」)",
              rc == 0 and "2 part(s) targeted" in out and "읽지 못했다" not in out and "o.k" in made, (rc, made, out[-400:]))

        # RD-1 — 옵션 꼴(Vol_I *PART Card 3 ~ 11)은 한 블록의 「제목 + 카드 2 + 옵션 카드」 되풀이 · RD-Q2 — 층 MID 꼴만 있으면 rc 1
        def hexel(eid, pid, base):
            return "%8d%8d" % (eid, pid) + "".join("%8d" % (base + k) for k in range(8))

        def cube(base, x0):
            pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
            return ["%8d%16.6f%16.6f%16.6f" % (base + k, x0 + x, y, z) for k, (x, y, z) in enumerate(pts)]
        I3 = lambda ircs: "%10.3f%10.3f%10.3f%10.3e%10d%10d" % (0.5, 0.5, 0.5, 1e-6, ircs, 0)
        I4 = "%10.3e%10.3e%10.3e%10.3e%10.3e%10.3e" % (1e-6, 0, 0, 1e-6, 0, 1e-6)
        I5 = "%10.3f%10.3f%10.3f%10.3f%10.3f%10.3f" % (0, 0, 0, 0, 0, 0)
        I6 = "%10.3f%10.3f%10.3f%10.3f%10.3f%10.3f%10d" % (1, 0, 0, 0, 1, 0, 0)
        card = lambda pid: "%10d%10d%10d" % (pid, 1, 1)
        opt_cases = (
            ("*PART_CONTACT 두 파트", ["*PART_CONTACT", "PC1", card(1), "%10.3f%10.3f" % (0.2, 0.1), "PC2", card(2), "%10.3f%10.3f" % (0.2, 0.1)], [1, 2]),
            ("*PART_PRINT 두 파트", ["*PART_PRINT", "PP1", card(1), "%10d" % 1, "PP2", card(2), "%10d" % 1], [1, 2]),
            ("*PART_FIELD", ["*PART_FIELD", "PF1", card(1), "%10d" % 7], [1]),
            ("*PART_CONTACT_FIELD 두 파트", ["*PART_CONTACT_FIELD", "A", card(1), "%10.3f" % 0.2, "%10d" % 7, "B", card(2), "%10.3f" % 0.2, "%10d" % 7], [1, 2]),
            ("*PART_INERTIA 두 파트(IRCS 0)", ["*PART_INERTIA", "PI1", card(1), I3(0), I4, I5, "PI2", card(2), I3(0), I4, I5], [1, 2]),
            ("*PART_INERTIA 두 파트(IRCS 1 — Card 6)", ["*PART_INERTIA", "PI1", card(1), I3(1), I4, I5, I6, "PI2", card(2), I3(1), I4, I5, I6], [1, 2]),
            ("*PART_REPOSITION_PRINT · 빈 옵션 카드", ["*PART_REPOSITION_PRINT", "RP1", card(1), "%10d%10d%10d" % (1, 0, 0), "", "RP2", card(2),
                                                     "%10d%10d%10d" % (1, 0, 0), "%10d" % 1], [1, 2]),
        )
        for k, (label, partlines, pids) in enumerate(opt_cases):
            dd = os.path.join(root, "rd1_%d" % k)
            os.makedirs(dd)
            L = ["*KEYWORD", "*NODE"]
            for j, pid in enumerate(pids):
                L += cube(100 * (j + 1), 3.0 * j)
            L += ["*ELEMENT_SOLID"] + [hexel(10 + j, pid, 100 * (j + 1)) for j, pid in enumerate(pids)]
            L += partlines + ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"]
            put(os.path.join(dd, "m.k"), "\n".join(L) + "\n")
            put(os.path.join(dd, "h.yaml"), "model: m.k\noutput: o.k\nmode: selective\ndt_target: 1.0e-5\n")
            rc, out, made = sh(binary, dd, "hfdamp", "h.yaml")
            check("R-11 ★RD-1 hfdamp selective · %s → 「%d part(s) targeted」 · 경고 없음(12-19 판은 둘째 파트 · _FIELD 파트를 말없이 뺐다)" % (label, len(pids)),
                  rc == 0 and "%d part(s) targeted" % len(pids) in out and "[WARN]" not in out and "Falling back" not in out, (rc, out[-400:]))
        # RD-Q2 — 층 MID 꼴(_STACKED_ELEMENTS · _COMPOSITE)만 있으면 rc 1 · 다른 파트를 고르면 경고
        for k, (label, extra, want_rc) in enumerate((
                ("*PART_STACKED_ELEMENTS 만", ["*PART_STACKED_ELEMENTS", "PS1", "%10d%10d" % (1, 1), "%10d%10d%10d%10d" % (1, 1, 1, 0)], 1),
                ("*PART_COMPOSITE 만", ["*PART_COMPOSITE", "PCO", "%10d%10d" % (1, 0), "%10d%10.3e%10.3f" % (1, 0.5, 0.0)], 1),
                ("*PART_COMPOSITE + 맨 *PART 파트(고른다)", ["*PART_COMPOSITE", "PCO", "%10d%10d" % (9, 0), "%10d%10.3e%10.3f" % (1, 0.5, 0.0),
                                                          "*PART", "P1", card(1)], 0))):
            dd = os.path.join(root, "rdq2_%d" % k)
            os.makedirs(dd)
            L = ["*KEYWORD", "*NODE"] + cube(100, 0.0) + ["*ELEMENT_SOLID", hexel(10, 1, 100)] + extra + \
                ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10.3e%10.3e%10.3f" % (1, 7.85e-9, 2.1e5, 0.3), "*END"]
            put(os.path.join(dd, "m.k"), "\n".join(L) + "\n")
            put(os.path.join(dd, "h.yaml"), "model: m.k\noutput: o.k\nmode: selective\ndt_target: 1.0e-5\n")
            rc, out, made = sh(binary, dd, "hfdamp", "h.yaml")
            want = "층마다 MID 를 두는 *PART 블록 1 개를 읽지 않았다"
            if want_rc:
                check("R-11 ★RD-Q2 hfdamp selective · %s → rc 1 · 「%s」 · 전체 감쇠로 바꾸지 않는다(예전 「Falling back to global」 rc 0)" % (label, want),
                      rc == 1 and want in errs(out) and "전체 감쇠(PSID=0)로 바꾸지 않는다" in errs(out) and "Falling back" not in out and not made,
                      (rc, made, out[-400:]))
            else:
                check("R-11 ★RD-Q2 대조 — hfdamp selective · %s → rc 0 · 「1 part(s) targeted」 · [WARN] 「%s … 그 파트는 보지 않았다」" % (label, want),
                      rc == 0 and "1 part(s) targeted" in out and want in out and "그 파트는 보지 않았다" in out, (rc, out[-400:]))

        print("[R-12 RD-2 인클루드 폭 물려받기 임시 사본 — 0600 · 남지 않는다]")
        tdir = os.path.join(root, "tmpd")
        os.makedirs(tdir)
        env = dict(os.environ, TMPDIR=tdir)
        for f in ("o.k",):
            if os.path.exists(os.path.join(idr, f)):
                os.remove(os.path.join(idr, f))
        strace = shutil.which("strace")
        trace = os.path.join(root, "strace.log")
        args = ([strace, "-f", "-e", "trace=open,openat", "-o", trace] if strace else []) + [binary, "assemble", "c.yaml"]
        p = subprocess.run(args, cwd=idr, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace", env=env)
        left = [f for f in os.listdir(tdir) if ".kr_tmp_incw_" in f]
        check("R-12 RD-2 I10 주 덱 + `*KEYWORD` 없는 인클루드 · split → rc 0 · 임시 사본이 TMPDIR 에 남지 않는다", p.returncode == 0 and not left,
              (p.returncode, left, (p.stdout + p.stderr)[-300:]))
        if strace:
            first = {}   # 임시 사본 경로마다 처음 만든 열기(뒤의 ofstream 다시 열기는 이미 0600 인 파일을 자른다)
            for l in open(trace, encoding="utf-8", errors="replace"):
                m = re.search(r'"([^"]*\.kr_tmp_incw_[^"]*)"', l)
                if m and "O_CREAT" in l and m.group(1) not in first:
                    first[m.group(1)] = l.strip()
            check("R-12 ★RD-2 임시 사본은 O_EXCL · 0600 으로 처음 만든다(예전 공용 temp 에 ofstream 0644)",
                  bool(first) and all("O_EXCL" in l and "0600" in l for l in first.values()), list(first.values())[:3])
        else:
            check("R-12 RD-2 임시 사본 권한 — strace 가 없어 재지 않는다(건너뜀)", True)

        print("[R-8 mB5 인클루드 깊이 상한]")
        dd = os.path.join(root, "deep")
        depth = 20
        for k in range(depth):
            nxt = ["*INCLUDE", "d%02d.k" % (k + 1)] if k + 1 < depth else tin.NODE
            tin.write(os.path.join(dd, "d%02d.k" % k), ["*KEYWORD"] + nxt + ["*END"])
        tin.write(os.path.join(dd, "main.k"), ["*KEYWORD", "*INCLUDE", "d00.k"] + tin.ELEM + tin.REST + ["*END"])
        rc, out, text = tin.run(binary, dd, "assemble", body)
        check("R-8 mB5 절점이 깊이 상한 아래 인클루드에만 · split → rc 1 · 「인클루드 깊이 상한에 걸려 더 따라가지 않았다」 · 출력 없음",
              rc == 1 and "split: 대상 요소가 정의되지 않은 절점" in out and "인클루드 깊이 상한에 걸려 더 따라가지 않았다" in errs(out) and text is None,
              (rc, out[-400:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:600])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
