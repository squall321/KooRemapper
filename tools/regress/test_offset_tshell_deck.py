#!/usr/bin/env python3
# offset 의 element_type: tshell 산출이 매뉴얼대로의 TSHELL 덱인지 보는 회귀 시험
"""`offset` 의 `element_type: tshell` 산출이 **매뉴얼대로의 TSHELL 덱**인가.

왜 이 시험이 있나 (2026-10-16).

  커밋된 예제 `examples/offset/03_tshell_result.k` 가 TSHELL 덱이 아니었다 —
    · 요소를 **4절점 `*ELEMENT_SHELL`** 로 썼다. 압출이 만든 8절점 중 윗면 넷이 빠지고, `*SECTION_TSHELL`
      파트를 셸 요소가 썼다
    · `*SECTION_TSHELL` 에 **ELFORM 16** 을 썼다 — TSHELL 의 정식은 1·2·3·5·6·7 뿐이다(Vol_I 229493-229500)
    · 셸 섹션처럼 **두께 줄(T1~T4)** 을 붙였다 — TSHELL 섹션에는 두께 카드가 없고 Card 2 는 ICOMP=1 일 때의
      각도 카드다. ICOMP=0 이면 그 줄은 **새 섹션 세트**로 읽힌다
    · 삼각 바닥은 `[b0,b1,b2,t0,t1,t2,0,0]` — 매뉴얼의 쐐기 꼴은 n1,n2,n3,n3,n4,n5,n6,n6 이다
      (`*ELEMENT_TSHELL` Remark 「Orientation」)
  (회귀 문서 `tests/offset/README_REGRESSION.md` 도 「TSHELL 요소」를 기대했지만 산출은 셸이었다.)

무엇을 보나.
  A 사각 바닥 1층(arc30_flat) — `*ELEMENT_TSHELL` 만(새 파트에 셸 0) · 줄마다 0 아닌 8절점 · 아랫면 4와 윗면 4가
    서로 다르고 그 거리가 층 두께 · `*SECTION_TSHELL` 데이터 줄 하나 · ELFORM ∈ {1,2,3,5,6,7}
  B 2층 — 요소 수 = 면 × 2 · 1층 윗면 = 2층 아랫면(절점 공유)
  C 삼각 바닥(사면체 하나 — 바깥면이 전부 삼각) — 쐐기 꼴 N4 = N3 · N8 = N7, 바닥 셋은 서로 다르다
  D ★연결 모드가 솔리드와 같은 뜻이다(2026-10-16 · 사용자 결정) — 예전에는 TSHELL 이 `connection_mode` 를 건너뛰어
    기본값 tied 로 만든 층이 원본 면 위의 **겹친 새 절점**에 떠 있었다.
    tied(기본) = 아랫면이 **원래 절점** · czm = 아랫면이 새 복제 절점이고 원본 면과 그것을 잇는 코히시브가 면 수만큼 ·
    contact = 아랫면이 새 복제 절점이고 접촉 안내가 붙는다

  C · E 의 사면체는 -z 바닥면(삼각)을 돌출한다 — 솔리드 원천은 바깥 법선이 방향과 45° 안인 면만 돌출한다(2026-12-03 D13 · 회귀
    test_offset_solid_faces). 예전엔 +z 로 네 면을 다 밀었다.

usage: test_offset_tshell_deck.py <KooRemapper 바이너리>
"""
import math
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail)[:300]))
    print("  %-62s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def blocks(path):
    """키워드(접미사 뗀 첫 토큰) → 데이터 줄 목록들."""
    out, kw = [], None
    for l in open(path, encoding="utf-8", errors="replace").read().splitlines():
        if l.startswith("*"):
            kw = l.split()[0].upper().rstrip("%+-")
            out.append((kw, []))
        elif out and l.strip() and not l.lstrip().startswith("$"):
            out[-1][1].append(l)
    return out


def blocks_text(text):
    """글에서 바로 — 입력 덱의 절점 집합을 보려고."""
    out = []
    for l in text.splitlines():
        if l.startswith("*"):
            out.append((l.split()[0].upper().rstrip("%+-"), []))
        elif out and l.strip() and not l.lstrip().startswith("$"):
            out[-1][1].append(l)
    return out


def ints(line, w=8):
    return [int(line[i:i + w]) for i in range(0, len(line.rstrip()), w) if line[i:i + w].strip()]


def nodes_of(bl):
    xyz = {}
    for kw, data in bl:
        if kw == "*NODE":
            for l in data:
                xyz[int(l[:8])] = tuple(float(l[8 + 16 * k: 24 + 16 * k]) for k in range(3))
    return xyz


YAML = ("base_model: deck.k\noutput: out\noperations:\n  - type: offset\n    source_pid: 1\n"
        "    element_type: tshell\n    thickness: 1.5\n    shell_thickness: 1.5\n    num_layers: %d\n"
        "    offset_direction: +z\n    new_pid: 10\n    part_title: \"TShell\"\n    material_card: |\n"
        "      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
        "           @MID@       2.0     12000      0.25\n")
TET = """*KEYWORD
*NODE
       1             0.0             0.0             0.0
       2             1.0             0.0             0.0
       3             0.0             1.0             0.0
       4             0.0             0.0             1.0
*PART
tet
         1         1         1
*SECTION_SOLID
         1        10
*MAT_ELASTIC
         1    7.8E-9  210000.0       0.3
*ELEMENT_SOLID
       1       1       1       2       3       4       4       4       4       4
*END
"""


CZM_CARD = ("    czm_material_card: |\n      *MAT_COHESIVE_MIXED_MODE\n"
            "      $#     mid        ro     roflg   intfail        en        et       gic      giic\n"
            "       @CZM_MID@       2.0         0       1.0     20000     10000       0.5       0.5\n"
            "      $#     xmu         t         s       und       utd     gamma\n"
            "             2.0       1.0       1.0\n")


def run(binary, deck_body, layers, mode=None, raw=False, direction="+z"):
    d = tempfile.mkdtemp(prefix="otd_")
    try:
        open(os.path.join(d, "deck.k"), "w", encoding="utf-8").write(deck_body)
        y = (YAML % layers).replace("offset_direction: +z", "offset_direction: " + direction)
        if mode:
            y += "    connection_mode: %s\n" % mode + (CZM_CARD if mode == "czm" else "")
        open(os.path.join(d, "c.yaml"), "w", encoding="utf-8").write(y)
        r = subprocess.run([binary, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300,
                           encoding="utf-8", errors="replace")
        out = os.path.join(d, "out.k")
        if r.returncode != 0 or not os.path.exists(out):
            return None, (r.stdout + r.stderr)[-300:]
        if raw:
            return blocks(out), open(out, encoding="utf-8", errors="replace").read()
        return blocks(out), ""
    finally:
        shutil.rmtree(d, ignore_errors=True)


def tshell_lines(bl, pid=10):
    ts = [ints(l) for kw, data in bl if kw == "*ELEMENT_TSHELL" for l in data]
    shells = [ints(l) for kw, data in bl if kw == "*ELEMENT_SHELL" for l in data]
    return [t for t in ts if len(t) >= 2 and t[1] == pid], [s for s in shells if len(s) >= 2 and s[1] == pid]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    arc = open(os.path.join(REPO, "examples", "arc30", "arc30_flat.k"), encoding="utf-8").read()

    print("[A 사각 바닥 1층]")
    bl, log = run(binary, arc, 1)
    if check("A rc 0", bl is not None, log):
        ts, sh = tshell_lines(bl)
        check("A 새 파트는 *ELEMENT_TSHELL 로만(셸 0)", ts and not sh, "tshell=%d shell=%d" % (len(ts), len(sh)))
        check("A 줄마다 0 아닌 8절점", all(len(t) == 10 and all(t[2:]) for t in ts),
              [t for t in ts if len(t) != 10 or not all(t[2:])][:2])
        check("A 아랫면 4 와 윗면 4 가 서로 다르다",
              all(not (set(t[2:6]) & set(t[6:10])) for t in ts), ts[:1])
        xyz = nodes_of(bl)
        dist = [math.dist(xyz[t[2 + k]], xyz[t[6 + k]]) for t in ts[:50] for k in range(4)]
        check("A 위아래 거리 = 층 두께 1.5", dist and all(abs(x - 1.5) < 1e-6 for x in dist),
              "dist %s" % sorted(set(round(x, 6) for x in dist))[:4])
        sec = [data for kw, data in bl if kw == "*SECTION_TSHELL"]
        check("A *SECTION_TSHELL 데이터 줄 하나(두께 줄 없음)", len(sec) == 1 and len(sec[0]) == 1, sec)
        elform = ints(sec[0][0], 10)[1] if sec and sec[0] else None
        check("A ELFORM 이 TSHELL 정식(1·2·3·5·6·7)", elform in (1, 2, 3, 5, 6, 7), elform)
        n_faces = len(ts)

    print("[B 2층]")
    bl2, log = run(binary, arc, 2)
    if check("B rc 0", bl2 is not None, log):
        ts2, _ = tshell_lines(bl2)
        check("B 요소 수 = 면 × 2", bl is not None and len(ts2) == 2 * n_faces, "%d vs %d" % (len(ts2), 2 * n_faces))
        tops = {tuple(t[6:10]) for t in ts2}
        bots = {tuple(t[2:6]) for t in ts2}
        check("B 1층 윗면 = 2층 아랫면(절점 공유)", len(tops & bots) == n_faces, len(tops & bots))

    print("[C 삼각 바닥 — 쐐기]")
    # 사면체의 -z 바닥면(삼각)을 돌출한다 — 솔리드 원천은 방향에 맞는 면만 돌출한다(2026-12-03 D13). +z 에는 맞는 면이 없다
    #   (빗면 법선 (1,1,1)/√3 은 +z 와 54.7° — 45° 밖) — 예전엔 +z 로 네 면을 다 밀었다
    bl3, log = run(binary, TET, 1, direction="-z")
    if check("C rc 0", bl3 is not None, log):
        ts3, sh3 = tshell_lines(bl3)
        check("C 삼각 면 → TSHELL(셸 0)", len(ts3) >= 1 and not sh3, "tshell=%d shell=%d" % (len(ts3), len(sh3)))
        check("C 쐐기 꼴 N4 = N3 · N8 = N7 · 바닥 셋이 서로 다르다",
              ts3 and all(t[5] == t[4] and t[9] == t[8] and len({t[2], t[3], t[4]}) == 3 and all(t[2:]) for t in ts3),
              ts3[:2])


    print("[D 연결 모드 — 솔리드와 같은 뜻]")
    src_nodes = set(nodes_of(blocks_text(arc)))
    for mode in (None, "tied", "czm", "contact"):
        tag = mode or "기본(tied)"
        bl_m, text = run(binary, arc, 1, mode=mode, raw=True)
        if not check("D %-10s rc 0" % tag, bl_m is not None, text):
            continue
        ts_m, _ = tshell_lines(bl_m)
        bottoms = {n for t in ts_m for n in t[2:6]}
        new_nodes = set(nodes_of(bl_m)) - src_nodes
        if mode in (None, "tied"):
            check("D %-10s ★아랫면이 원래 절점이다(층이 원본 면에 붙는다)" % tag,
                  bottoms and bottoms <= src_nodes, len(bottoms - src_nodes))
            check("D %-10s 새 절점은 윗면 몫뿐이다(겹친 절점을 만들지 않는다)" % tag,
                  {n for t in ts_m for n in t[6:10]} == new_nodes, (len(new_nodes)))
        else:
            check("D %-10s 아랫면이 새 복제 절점이다(원본에서 뗀다)" % tag,
                  bottoms and not (bottoms & src_nodes), len(bottoms & src_nodes))
            xyz = nodes_of(bl_m)
            coincide = all(any(xyz[b] == xyz[o] for o in src_nodes) for b in list(bottoms)[:50])
            check("D %-10s 복제 절점은 원본 면과 같은 자리다" % tag, coincide)
        if mode == "czm":
            czm = [ints(l) for kw, data in bl_m if kw == "*ELEMENT_SOLID" for l in data]
            czm_pids = {c[1] for c in czm if len(c) >= 10} - {1}
            cz = [c for c in czm if len(c) >= 10 and c[1] in czm_pids]
            check("D czm        코히시브가 면 수만큼(TSHELL 1층 = 면 수)", len(cz) == len(ts_m), (len(cz), len(ts_m)))
            check("D czm        코히시브 아랫면 = 원래 절점 · 윗면 = TSHELL 아랫면",
                  cz and all(set(c[2:6]) <= src_nodes and set(c[6:10]) <= bottoms for c in cz))
        if mode == "contact":
            check("D contact    접촉 안내가 붙는다", "connection_mode: contact" in text)

    print("[E 셸 층 — 연결 모드를 타지 않는다(2026-10-16 · 사용자 결정 「권장대로」)]")
    def run_shell(mode, keep=False):
        d = tempfile.mkdtemp(prefix="otd_sh_")
        try:
            open(os.path.join(d, "deck.k"), "w", encoding="utf-8").write(TET)
            y = (YAML % 1).replace("element_type: tshell", "element_type: shell").replace(
                "offset_direction: +z", "offset_direction: -z")   # 바닥면 하나(D13 — C 와 같은 까닭)
            if mode:
                y += "    connection_mode: %s\n" % mode + (CZM_CARD if mode == "czm" else "")
            open(os.path.join(d, "c.yaml"), "w", encoding="utf-8").write(y)
            r = subprocess.run([binary, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300,
                               encoding="utf-8", errors="replace")
            out_k = os.path.join(d, "out.k")
            made = os.path.exists(out_k)
            if keep:
                return r.returncode, r.stdout + r.stderr, made, open(out_k, encoding="utf-8").read() if made else ""
            return r.returncode, r.stdout + r.stderr, made
        finally:
            shutil.rmtree(d, ignore_errors=True)
    rc, out, made = run_shell("czm")
    check("E 셸 + czm — rc 1 · 산출 없음 · 까닭을 말한다(예전엔 rc 0 · 코히시브 0개)",
          rc == 1 and not made and "셸 층은 원본 면과 떨어진" in out, (rc, made, out[-200:]))
    rc, out, made, text = run_shell(None, keep=True)
    tied = [blk for blk in text.split("\n*") if blk.startswith("CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET")]
    check("E 셸 + 기본(tied) — ★원본 면과 묶음 접촉 하나(*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET · 2026-10-17)",
          rc == 0 and made and len(tied) == 1 and "셸 층을 원본 면에 묶었다" in out, (rc, len(tied), out[-200:]))
    if tied:
        sets = {}
        for blk in text.split("\n*SET_SEGMENT\n")[1:]:
            rows = [ln for ln in blk.split("\n*")[0].splitlines() if ln.strip() and not ln.startswith("$")]
            sets[int(rows[0])] = [[int(ln[k:k + 10]) for k in range(0, 40, 10)] for ln in rows[1:]]
        c1 = [ln for ln in tied[0].splitlines()[1:] if ln.strip() and not ln.startswith("$")][0]
        ssid, msid = int(c1[0:10]), int(c1[10:20])
        src = {1, 2, 3, 4}
        sl, ms = sets.get(ssid, []), sets.get(msid, [])
        check("E 셸 tied — slave 세트는 새 셸 층 절점뿐 · master 세트는 원본 면 절점뿐 · 세그먼트 수가 같다",
              sl and ms and len(sl) == len(ms) and all(n not in src for g in sl for n in g)
              and all(n in src for g in ms for n in g), (len(sl), len(ms), sl[:1], ms[:1]))
        check("E 셸 tied — sstyp = mstyp = 0(세그먼트 세트) · 새 세트 번호가 덱 세트와 겹치지 않는다",
              c1[20:30].strip() == "0" and c1[30:40].strip() == "0" and ssid != msid, c1)
    for mode in ("contact", "none"):
        rc, out, made, text = run_shell(mode, keep=True)
        check("E 셸 + %s — rc 0 · 묶음 접촉 없음(떨어진 층이 그 뜻과 같다)" % mode,
              rc == 0 and made and "CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET" not in text, (rc, out[-200:]))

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
