#!/usr/bin/env python3
# 줄마다 절점 칸이 있는 카드(정본 표 ④ · 보간 구속)를 info --strict · meshfix · rebind · 절점을 지우는 op · 이월 적용이 보는지 재는 회귀 시험
"""**줄마다 절점 칸이 있는 카드** — 온도 · 열 하중 · 이력 _ID · _LOCAL · 선형 구속 · 점용접 · 보간 구속 (2026-12-21 · 사용자 결정).

결정 — 「정본 noderefs::find 에 넣어 --strict 는 rc 1, meshfix · rebind · 이월 적용은 그 카드를 보고, 지운 절점이 이 카드에 남으면 자동으로 고치지
않고 rc 1 과 목록으로 말한다(보간 · 선형 구속은 줄 하나를 빼면 가중 · 식이 바뀐다).」

왜 이 시험이 있나 — 이 전 판(a1da83c5)은 열여섯 카드가 없는 절점을 가리켜도 `info --strict` 가 rc 0 이었고, meshfix · restack · merge · replace ·
cnrb2solid 가 지운 절점을 가리킨 채 rc 0 으로 덱을 냈다. 이월 적용은 그 카드가 덱에 있기만 해도(고치는 PID 를 가리키지 않아도) 거절했다.

  A 카드 전수 × 칸 꼴(8칸 · I10 · LONG=Y · `+` · 콤마) × 정의됨 / 안 됨 — --strict 의 rc 와 짚은 줄
  B 절점이 아닌 칸(LCID · WID · HEADING · CIDI · ITYP 1 의 세트 · 세트 이력)을 절점으로 읽지 않는다 · `&` 와 어긋난 칸 · 표 밖 꼴은 센다
  C 인클루드 안   D meshfix   E rebind   F restack · merge · replace · cnrb2solid   G 이월 적용
  H 기존 카드(세트 · 세그먼트 · SPC · 하중 · 이력 · PNODE · 좌표계 …)도 replace · cnrb2solid · merge 가 같은 규칙으로(12-22 「같이 막는다」)
  I 12-22 검토가 찾은 자리 — 이름이 다른 변종 · 조인트 · 보 족 · 읽지 못한 줄 [WARN] · LONG=Y · merge 의 낱 절점 · 한 블록의 CNRB 여럿 · 줄 번호 글

usage: test_node_line_cards.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import test_apply_carryover_plan as AC  # noqa: E402 — 계획 스테이징
import test_dangling_node_refs as DN  # noqa: E402 — 덱 · gmsh 자리
import test_dead_node_list_cards as RL  # noqa: E402 — restack 설정
import test_rebind_after_remesh as RB  # noqa: E402 — 두 덱

REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    return cond


# 카드마다 (키워드, 줄들, 절점 값 표시 자리) — 값 "N" 이 재는 절점 · "M" 은 늘 있는 다른 절점. 글은 그대로 칸 밖에 붙는다(None 앞까지 칸).
CARDS = [
    ("*INITIAL_TEMPERATURE_NODE", [["M", "25.0"], ["N", "25.0"]]),
    ("*BOUNDARY_TEMPERATURE_NODE", [["N", 0, "25.0"]]),
    ("*LOAD_THERMAL_CONSTANT_NODE", [["N", "25.0"]]),
    ("*LOAD_THERMAL_VARIABLE_NODE", [["N", "1.0", "25.0", 7]]),
    ("*DATABASE_HISTORY_NODE_ID", [["M", None, "corner one"], ["N", None, "left, 999 & side"]]),
    ("*DATABASE_HISTORY_NODE_LOCAL", [["N", 0, 0, 0]]),
    ("*DATABASE_HISTORY_NODE_LOCAL_ID", [["M", 0, 0, 0], [None, "999"], ["N", 0, 0, 0], [None, "999 head"]]),
    ("*CONSTRAINED_LINEAR_GLOBAL", [[999], ["M", 1, "1.0"], ["N", 1, "-1.0"]]),
    ("*CONSTRAINED_LINEAR_LOCAL", [[999], ["M", 1, 0, "1.0"], ["N", 1, 0, "-1.0"]]),
    ("*CONSTRAINED_SPOTWELD", [["M", "N", "0.0"]]),
    ("*CONSTRAINED_SPOTWELD_ID", [[999], ["N", "M", "0.0"]]),
    ("*CONSTRAINED_SPOTWELD_FILTERED_FORCE", [["M", "N"], [999, "0.1"]]),
    ("*CONSTRAINED_SPOTWELD_ID_FILTERED_FORCE", [[999], ["M", "N"], [999, "0.1"]]),
    ("*CONSTRAINED_SPOTWELD_FILTERED_FORCE_ID", [[999], ["N", "M"], [999, "0.1"]]),
    ("*CONSTRAINED_INTERPOLATION", [[999, "M", 123, 0, 0], ["N", 123, "1.0"], ["M", 123, "1.0"]]),
    ("*CONSTRAINED_INTERPOLATION", [[999, "N", 123, 0, 0], ["M", 123, "1.0"]]),
    ("*CONSTRAINED_INTERPOLATION_LOCAL", [[999, "M", 123, 0, 0], ["M", 123, "1.0"], [999], ["N", 123, "1.0"], [999]]),
]


def rows(lines, n, m=1, w=10, comma=False):
    out = []
    for r in lines:
        txt = ""
        if None in r:
            k = r.index(None)
            r, txt = r[:k], r[k + 1]
        v = [n if x == "N" else m if x == "M" else x for x in r]
        out.append((",".join(str(x) for x in v) + ("," if txt and v else "") + txt) if comma else "".join("%*s" % (w, x) for x in v) + txt)
    return out


def put(path, lines):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def long_box():
    """DN.box 의 LONG=Y 판 — 모든 칸 20."""
    out, kw = [], None
    for l in DN.box():
        if l.startswith("*"):
            kw = l
            out.append(l + (" LONG=Y" if l == "*KEYWORD" else ""))
        elif kw == "*NODE":
            out.append("%20d" % int(l[:8]) + "".join("%20s" % l[8 + 16 * k:24 + 16 * k].strip() for k in range(3)))
        elif kw == "*ELEMENT_SOLID":
            v = [l[k:k + 8].strip() for k in range(0, len(l), 8)]
            out += ["".join("%20s" % x for x in v)]
        elif kw == "*PART" and not l[:10].strip().isdigit():
            out.append(l)
        else:
            out.append("".join("%20s" % l[k:k + 10].strip() for k in range(0, len(l), 10)))
    return out


def hits(out, kw):
    return [(int(a), int(v)) for a, k, v in DN.node_items(out) if k == kw]


def skipped(out):
    m = re.search(r"검사하지 않은 자리 (\d+)곳", out)
    return int(m.group(1)) if m else 0


def block(path, kw):
    """그 키워드 첫 블록의 데이터 줄."""
    L = open(path, encoding="utf-8", errors="replace").read().splitlines()
    for i, l in enumerate(L):
        if l.strip().upper() == kw:
            out = []
            for x in L[i + 1:]:
                if x.startswith("*"):
                    break
                if not x.startswith("$"):
                    out.append(x)
            return out
    return None


def cards(pairs, w=10, suffix=""):
    """[(CARDS 차례, 재는 절점, 다른 절점)] → 덱 줄(w — 칸 폭 · suffix — 키워드 폭 접미사)"""
    out = []
    for k, n, m in pairs:
        out += [CARDS[k][0] + suffix] + rows(CARDS[k][1], n, m, w=w)
    return out


def long_deck(text):
    """표준 폭 덱 글 → LONG=Y(모든 칸 20 · 제목 줄은 그대로)"""
    out, kw, n = [], "", 0
    for l in text.splitlines():
        if l.startswith("*"):
            kw, n = l.split()[0].upper(), 0
            out.append("*KEYWORD LONG=Y" if kw == "*KEYWORD" else l)
        elif not l.startswith("$") and l.strip():
            n += 1
            if ((kw.endswith("_TITLE") or kw == "*TITLE") and n == 1) or (kw.startswith("*PART") and n % 2 == 1):
                out.append(l)
                continue
            f = ([l[:8]] + [l[8 + 16 * k:24 + 16 * k] for k in range(3)] if kw == "*NODE" else
                 [l[i:i + 8] for i in range(0, len(l), 8)] if kw.startswith("*ELEMENT") else [l[i:i + 10] for i in range(0, len(l), 10)])
            out.append("".join("%20s" % x.strip() for x in f).rstrip())
    return "\n".join(out) + "\n"


def part_a(b, d):
    print("[A 카드 전수 × 칸 꼴 × 정의됨 / 안 됨]")
    shapes = [("8칸", DN.box(), "", 10, False), ("I10", DN.box(i10=True), "", 10, False), ("LONG=Y", long_box(), "", 20, False),
              ("`+`", DN.box(), "+", 20, False), ("콤마", DN.box(), "", 10, True)]
    for tag, base, suffix, w, comma in shapes:
        bad, good = [], []
        for k, (kw, lines) in enumerate(CARDS):
            for n, sink in ((999, bad), (3, good)):
                r = rows(lines, n, w=w, comma=comma)
                put(os.path.join(d, "a.k"), base + [kw + suffix] + r + ["*END"])
                rc, out = DN.run(b, d, "info", "a.k", "--strict")
                want = [(len(base) + 2 + i, 999) for i, l in enumerate(lines) if "N" in l] if n == 999 else []
                if not (rc == (1 if n == 999 else 0) and hits(out, kw) == want and skipped(out) == 0):
                    sink.append((k, kw, rc, hits(out, kw), want, skipped(out), out[-200:]))
        check("A %s — 열일곱 꼴이 모두 없는 절점 999 를 그 줄에서만 짚고 rc 1" % tag, not bad, bad[:2])
        check("A %s — 절점 3 이면 rc 0 · 세지 않은 자리 0" % tag, not good, good[:2])


def part_b(b, d):
    print("[B 절점이 아닌 칸 · 세는 자리]")

    def one(extra):
        put(os.path.join(d, "b.k"), DN.box() + extra + ["*END"])
        rc, out = DN.run(b, d, "info", "b.k", "--strict")
        return rc, DN.node_items(out), skipped(out), out[-300:]
    r = one(["*CONSTRAINED_INTERPOLATION"] + rows([[1, 3, 123, 0, 1], [50, 123, "1.0"]], 0) + ["*SET_NODE_LIST", "%10d" % 999, "%10d" % 1,
            "*CONSTRAINED_INTERPOLATION"] + rows([[2, 3, 123, 0, 1], [999, 123, "1.0"]], 0))
    check("B-1 ITYP 1 의 INID 는 절점 세트 ID — 세트 999 를 절점으로 읽지 않는다(rc 0)", r[0] == 0 and not r[1], r)
    r = one(["*CONSTRAINED_INTERPOLATION"] + rows([[1, 999, 123, 0, 1], [50, 123, "1.0"]], 0))
    check("B-2 ITYP 1 이어도 DNID(종속 절점)는 절점이다 — 999 를 짚는다(rc 1)", r[0] == 1 and [x[2] for x in r[1]] == ["999"], r)
    r = one(["*DATABASE_HISTORY_NODE_SET_LOCAL"] + rows([[50, 0, 0]], 0))
    check("B-3 *DATABASE_HISTORY_NODE_SET_LOCAL 의 첫 칸은 세트 ID(세트 50 · 절점 50 은 없다) — 짚지도 세지도 않는다", r[0] == 0 and not r[1] and r[2] == 0, r)
    r = one(["*CONSTRAINED_SPOTWELD_NEWOPT"] + rows([[999, 1]], 0))
    check("B-4 표 밖 변종(*CONSTRAINED_SPOTWELD_…)은 계속 세기만 한다", r[0] == 0 and not r[1] and r[2] == 1, r)
    r = one(["*INITIAL_TEMPERATURE_NODE", "      &nid      25.0", "%10d      &tmp" % 999])
    check("B-5 `&` 절점 칸은 한 자리로 세고 · 다른 칸의 `&` 는 절점 읽기를 막지 않는다", r[0] == 1 and [x[2] for x in r[1]] == ["999"] and r[2] == 1, r)
    r = one(["*CONSTRAINED_INTERPOLATION", "         1       999       123         0      &ity", "%10d%10d" % (998, 123)])
    check("B-6 ITYP 가 `&` 면 INID 의 뜻을 몰라 세고(998 을 짚지 않는다) DNID 999 는 짚는다", [x[2] for x in r[1]] == ["999"] and r[2] == 1, r)
    r = one(["*INITIAL_TEMPERATURE_NODE", "999 25.0"])
    check("B-7 칸이 어긋난 줄은 조용히 넘기지 않고 센다", not r[1] and r[2] == 1, r)
    r = one(["*CONSTRAINED_SPOTWELD", "       999 ,       998"])
    check("B-8 첫 칸 너머의 콤마도 칸이 둘인 카드에서는 자유형식이다(998 · 999 를 한 줄로 짚는다)", r[0] == 1 and len(r[1]) == 1 and r[2] == 0, r)


def part_c(b, d):
    print("[C 인클루드 안]")
    put(os.path.join(d, "inc.k"), ["*KEYWORD"] + cards([(0, 999, 1), (14, 3, 1)]) + ["*END"])
    put(os.path.join(d, "main.k"), DN.box() + ["*INCLUDE", "inc.k", "*END"])
    rc, out = DN.run(b, d, "info", "main.k", "--strict")
    check("C-1 인클루드 안의 온도 카드가 없는 절점을 가리키면 rc 1 · 파일 이름과 그 안의 줄 4", rc == 1 and
          "line 4 *INITIAL_TEMPERATURE_NODE: 절점 999 이 정의되지 않았습니다 — 인클루드 inc.k" in out, out[-500:])


def part_d(b, d):
    print("[D meshfix]")
    g = DN.gmsh_path()
    if not check("D-0 gmsh 를 찾았다(dist/gmsh/gmsh 또는 KOOREMAPPER_GMSH)", bool(g)):
        return
    env = dict(os.environ, KOOREMAPPER_GMSH=g)
    DN.run(b, d, "generate", "--dim-i", "20", "--dim-j", "5", "arc", "demo")
    src = open(os.path.join(d, "demo_flat_tet.k")).read().splitlines()

    def coords(L):
        out, on = {}, False
        for l in L:
            if l.startswith("*"):
                on = l.strip().upper() == "*NODE"
            elif on and l.strip() and l[0] != "$":
                out[int(l[:8])] = tuple(round(float(l[8 + 16 * k:24 + 16 * k]), 6) for k in range(3))
        return out
    xyz = coords(src)
    lo, hi = [min(p[k] for p in xyz.values()) for k in range(3)], [max(p[k] for p in xyz.values()) for k in range(3)]
    corner = sorted(n for n, p in xyz.items() if all(p[k] in (lo[k], hi[k]) for k in range(3)))
    # 꼭짓점이 아닌 절점 — 다시 짜면(lc 5) 같은 자리에 절점이 없다
    other = next(n for n in sorted(xyz) if sum(xyz[n][k] in (lo[k], hi[k]) for k in range(3)) < 2)
    end = max(i for i, l in enumerate(src) if l.strip().upper() == "*END")
    every = list(range(len(CARDS)))

    def go(tag, add, more=""):
        put(os.path.join(d, tag + ".k"), src[:end] + add + src[end:])
        put(os.path.join(d, tag + ".yaml"), ["model: %s.k" % tag, "output: %s_o.k" % tag, "pid: 1", "lc_target: 5.0"] + ([more] if more else []))
        rc, out = DN.run(b, d, "meshfix", tag + ".yaml", env=env)
        return rc, out, os.path.join(d, tag + "_o.k")
    rc, out, o = go("mf", cards([(k, corner[0], corner[1]) for k in every]))
    ok = rc == 0 and os.path.exists(o)
    check("D-1 꼭짓점을 가리키는 열일곱 카드를 같은 자리 새 절점으로 바꿔 rc 0", ok, out[-400:])
    if ok:
        new = coords(open(o).read().splitlines())
        to = {p: n for n, p in new.items()}
        want = cards([(k, to.get(xyz[corner[0]]), to.get(xyz[corner[1]])) for k in every])
        got = open(o).read().splitlines()
        i = got.index(want[0])
        check("D-2 ★번호 칸만 바뀌었다 — 나머지 칸 · HEADING · LCID · WID 는 그대로", got[i:i + len(want)] == want,
              [x for x in zip(want, got[i:]) if x[0] != x[1]][:3])
        rc2, out2 = DN.run(b, d, "info", "mf_o.k", "--strict")
        check("D-3 그 산출이 info --strict 를 지난다", rc2 == 0, out2[-300:])
        rc, out, o = go("mf20", cards([(k, corner[0], corner[1]) for k in every], 20, "+"))
        want = cards([(k, to.get(xyz[corner[0]]), to.get(xyz[corner[1]])) for k in every], 20, "+")
        got = open(o).read().splitlines() if os.path.exists(o) else []
        i = got.index(want[0]) if want[0] in got else 0
        check("D-6 `+`(칸 20) 카드도 제 폭 · 제 자리에 번호 칸만 쓴다", rc == 0 and got[i:i + len(want)] == want,
              (rc, [x for x in zip(want, got[i:]) if x[0] != x[1]][:3]))
    for k in every:
        rc, out, o = go("mx", cards([(k, other, corner[0])]))
        if not check("D-4 %s — 같은 자리 절점이 없으면 덱을 쓰지 않고 rc 1 · 그 줄을 짚는다" % CARDS[k][0],
                     rc == 1 and not os.path.exists(o) and "%s: 절점 %d" % (CARDS[k][0], other) in out, out[-400:]):
            break
    rc, out, o = go("mp", cards([(14, other, corner[0])]), "preview: true")
    check("D-5 preview — gmsh 없이 보간 구속 줄을 짚는다", "*CONSTRAINED_INTERPOLATION: 절점 %d" % other in out and not os.path.exists(o), out[-400:])


def part_e(b, d):
    print("[E rebind_entities_after_remesh]")
    a0, b0 = RB.hexes(0.0, 2, 1, 1, 1, 1.0), RB.hexes(2.0, 2, 13, 3, 2, 1.0)
    old = RB.deck(os.path.join(d, "v1.k"), [(a0[0], a0[1], 1, "A"), (b0[0], b0[1], 2, "B")])
    b1, a1 = RB.hexes(2.0, 3, 1, 1, 4, 2.0 / 3.0), RB.hexes(0.0, 2, 21, 4, 5, 1.0)
    new = RB.deck(os.path.join(d, "v2.k"), [(b1[0], b1[1], 4, "B"), (a1[0], a1[1], 5, "A")])
    m = RB.expect_map(old, new)
    n1, n2 = a0[0][0][0], a0[0][4][0]

    def go(add):
        put(os.path.join(d, "e.k"), ["*KEYWORD"] + add + ["*END"])
        put(os.path.join(d, "e.yaml"), ["old_deck: v1.k", "new_deck: v2.k", "entities: e.k", "output: e_o.k"])
        if os.path.exists(os.path.join(d, "e_o.k")):
            os.remove(os.path.join(d, "e_o.k"))
        rc, out = DN.run(b, d, "rebind_entities_after_remesh", "e.yaml")
        p = os.path.join(d, "e_o.k")
        return rc, out, open(p).read().splitlines() if os.path.exists(p) else None
    every = range(len(CARDS))
    rc, out, got = go(cards([(k, n1, n2) for k in every]))
    check("E-1 열일곱 카드의 번호 칸만 제자리에서 새 번호로(나머지 바이트 그대로)", rc == 0 and got ==
          ["*KEYWORD"] + cards([(k, m[n1], m[n2]) for k in every]) + ["*END"], out[-400:])
    rc, out, got = go(cards([(k, n1, n2) for k in every], 20, "+"))
    check("E-5 `+`(칸 20) 카드도 제 폭 · 제 자리에 번호 칸만", rc == 0 and got == ["*KEYWORD"] + cards([(k, m[n1], m[n2]) for k in every], 20, "+") + ["*END"],
          out[-400:])
    gone = next(n for n, x, _y, _z in b0[0] if n not in m)
    rc, out, got = go(cards([(14, gone, n1)]))
    check("E-2 새 덱에 같은 자리가 없으면 rc 1 · 산출 없음 · 그 줄을 짚는다", rc == 1 and got is None and
          "*CONSTRAINED_INTERPOLATION: 절점 %d" % gone in out, out[-400:])
    v2 = open(os.path.join(d, "v2.k")).read()
    for kw, k in (("*CONSTRAINED_INTERPOLATION", 14), ("*CONSTRAINED_LINEAR_GLOBAL", 7)):
        put(os.path.join(d, "v2.k"), v2.replace("*END\n", "").splitlines() + cards([(k, m[n1], m[n2])]) + ["*END"])
        rc, out, got = go(cards([(k, n1, n2)]))
        check("E-3 %s 의 구속 번호 999 가 새 덱과 겹치면 거절" % kw, rc == 1 and got is None and "겹친다" in out and "구속(" in out, out[-400:])
    put(os.path.join(d, "v2.k"), v2.splitlines())
    rc, out, got = go(["*INITIAL_TEMPERATURE_NODE", "      &nid      25.0"])
    check("E-4 `&` 절점 칸은 단정하지 못해 거절", rc == 1 and got is None and "단정하지 못한" in out, out[-300:])


def part_f(b, d):
    print("[F 절점을 지우는 op — 자동으로 고치지 않고 rc 1 과 목록]")
    open(os.path.join(d, "box.yaml"), "w").write(RL.BOX)
    RL.run(b, d, "generate", "box", "box.yaml")
    base = open(os.path.join(d, "box.k")).read()
    every = range(len(CARDS))

    def lines_of(path):
        return open(path, encoding="utf-8", errors="replace").read().splitlines()

    def holds(path, add):   # 덧붙인 카드 줄이 차례 그대로 산출에 있나
        t = "\n".join(l for l in lines_of(path) if not l.startswith("$"))
        return "\n".join(add) in t

    def restack(tag, add, nl, warn=False, flags=(), extra_files=()):
        put(os.path.join(d, tag + ".k"), base.replace("*END", "\n".join(add) + "\n*END", 1).splitlines())
        for n, c in extra_files:
            put(os.path.join(d, n), c)
        y = RL.restack_yaml(tag + ".k", tag + "_o.k", nl)
        open(os.path.join(d, tag + ".yaml"), "w").write(y if warn else y.replace("pid_refs: warn\n", ""))
        rc, out = RL.run(b, d, "restack", tag + ".yaml", *flags)
        return rc, out, os.path.join(d, tag + "_o.k")
    # 둘로 쌓으면 중간면 67 · 68 자리에 새 절점이 선다 — 번호만 바꾼다
    rc, out, o = restack("r2", cards([(k, 67, 68) for k in every]), 2)
    if check("F-1 restack 둘로 — 산출이 있다 · rc 0", rc == 0 and os.path.exists(o), out[-400:]):
        L = lines_of(o)
        q = {}
        on = False
        for l in L:
            if l.startswith("*"):
                on = l.strip() == "*NODE"
            elif on and l.strip() and l[0] != "$":
                q[tuple(round(float(l[8 + 16 * k:24 + 16 * k]), 6) for k in range(3))] = int(l[:8])
        on, p0 = False, {}
        for l in base.splitlines():
            if l.startswith("*"):
                on = l.strip() == "*NODE"
            elif on and l.strip() and l[0] != "$":
                p0[int(l[:8])] = tuple(round(float(l[8 + 16 * k:24 + 16 * k]), 6) for k in range(3))
        want = cards([(k, q.get(p0[67]), q.get(p0[68])) for k in every])
        check("F-2 ★열일곱 카드가 같은 자리 새 절점으로 번호만 바뀌었다(WID · LCID · HEADING 그대로)", holds(o, want) and 67 not in q.values(), out[-300:])
        cells = sum(l.count("N") + l.count("M") for _k, ls in CARDS for l in ls)
        check("F-2b 옮긴 줄마다 (moved) · [정리] 가 옮긴 칸 수 %d 을 센다" % cells, "가리키던 자리 %d 건을 같은 자리에 생긴 새 층 노드로" % cells in out and
              all("%s (moved): 지운 노드 " % kw in open(o, encoding="utf-8").read() for kw, _l in CARDS), out[-600:])
        rc2, out2 = RL.run(b, d, "info", "r2_o.k", "--strict")
        check("F-3 그 산출이 info --strict 를 지난다", rc2 == 0, out2[-300:])
        rc, out, o = restack("r2w", cards([(k, 67, 68) for k in every], 20, "+"), 2)
        check("F-2c `+`(칸 20) 카드도 제 폭 · 제 자리에 번호 칸만", rc == 0 and holds(o, cards([(k, q.get(p0[67]), q.get(p0[68])) for k in every], 20, "+")), out[-300:])
    bad = []
    for k in every:
        add = cards([(k, 67, 1)])
        rc, out, o = restack("r3_%d" % k, add, 3)
        if "INTERPOLATION" in CARDS[k][0]:      # 보간 구속의 절점 칸은 파일을 쓰지 않는다(2026-12-23)
            good = rc == 1 and not os.path.exists(o) and re.search(r"%s\(line \d+\): 지운 절점 67\b" % re.escape(CARDS[k][0]), out)
            if not good: bad.append((CARDS[k][0], rc, out[-300:]))
            continue
        if not (rc == 1 and holds(o, add) and re.search(r"\[NODE\] line \d+ %s \(manual\): 지운 노드 67 " % re.escape(CARDS[k][0]), out)):
            bad.append((CARDS[k][0], rc, out[-300:]))
    rc, out, o = restack("r3p", cards([(9, 1, 67)], 20, "+"), 3)
    check("F-4b `+`(칸 20) 점용접의 둘째 칸도 읽는다(rc 1)", rc == 1 and "*CONSTRAINED_SPOTWELD (manual): 지운 노드 67 " in out, out[-300:])
    check("F-4 ★restack 셋으로(옮길 자리 없음) — 카드마다 줄을 빼지 않고 rc 1 · 카드 · 줄 · 절점을 말한다(보간 구속은 파일도 쓰지 않는다)", not bad, bad[:2])
    rc, out, o = restack("r3w", cards([(7, 67, 1)]), 3, warn=True)
    check("F-5 pid_refs: warn 이면 같은 목록 · rc 0 · 줄 그대로", rc == 0 and "지운 노드 67 을(를)" in out and holds(o, cards([(7, 67, 1)])), out[-300:])
    rc, out, o = restack("r3v", cards([(14, 67, 1)]), 3, warn=True)
    check("F-5b ★보간 구속은 pid_refs: warn 이어도 rc 1 · 파일을 쓰지 않는다", rc == 1 and not os.path.exists(o) and "지운 절점 67" in out, out[-300:])
    rc, out, o = restack("r3s", cards([(7, 67, 1)]), 3, flags=("--strict-no-write",))
    check("F-6 --strict-no-write 면 산출이 없다", rc == 1 and not os.path.exists(o), out[-300:])
    rc, out, o = restack("r2m", ["*CONSTRAINED_SPOTWELD"] + rows([["M", "N"]], 67, 1), 2)
    check("F-7 한 줄에 남는 절점과 지운 절점 — 지운 칸만 바뀐다", rc == 0 and (block(o, "*CONSTRAINED_SPOTWELD") or [""])[0][:10] == "%10d" % 1, out[-300:])
    # 네 겹을 둘로 — z 1.0(절점 133)은 같은 자리 새 절점이 있고 z 0.5(절점 67)는 없다. 한 줄에 둘 다 있으면 반만 바꾸지 않는다
    open(os.path.join(d, "box4.yaml"), "w").write(RL.BOX.replace("output: box.k", "output: box4.k").replace("nz: 2", "nz: 4"))
    RL.run(b, d, "generate", "box", "box4.yaml")
    four = open(os.path.join(d, "box4.k")).read()
    add = ["*CONSTRAINED_SPOTWELD", "%10d%10d" % (133, 67), "%10d%10d" % (133, 1)]
    put(os.path.join(d, "r4.k"), four.replace("*END", "\n".join(add) + "\n*END", 1).splitlines())
    open(os.path.join(d, "r4.yaml"), "w").write(RL.restack_yaml("r4.k", "r4_o.k", 2).replace("pid_refs: warn\n", ""))
    rc, out = RL.run(b, d, "restack", "r4.yaml")
    got = block(os.path.join(d, "r4_o.k"), "*CONSTRAINED_SPOTWELD") or ["", ""]
    check("F-19 한 줄의 지운 절점 둘 가운데 하나만 옮길 수 있으면 그 줄은 그대로 · 둘 다 말하고 rc 1(다른 줄은 옮긴다)",
          rc == 1 and got[0] == add[1] and got[1] != add[2] and got[1][10:20] == "%10d" % 1 and "지운 노드 133, 67 을(를)" in out, (rc, got, out[-300:]))
    rc, out, o = restack("r2c", ["*INITIAL_TEMPERATURE_NODE", "67,25.0"], 2)
    check("F-8 콤마 줄은 칸 자리가 없어 옮기지 않고 rc 1", rc == 1 and "지운 노드 67" in out and holds(o, ["67,25.0"]), out[-300:])
    rc, out, o = restack("ri", ["*INCLUDE", "ri_inc.k"], 3, extra_files=[("ri_inc.k", ["*KEYWORD"] + cards([(0, 67, 1)]) + ["*END"])])
    check("F-9 인클루드 안의 온도 줄도 이름과 줄로 말한다(rc 1)", rc == 1 and "*INITIAL_TEMPERATURE_NODE (manual): 지운 노드 67" in out and "(인클루드 ri_inc.k 의 줄 번호)" in out and
          "줄마다 노드 칸이 있는 카드만 읽었습니다" in out,
          out[-500:])
    rc, out, o = restack("rj", ["*INCLUDE", "rj_inc.k"], 3, extra_files=[("rj_inc.k", ["*KEYWORD", "*BOUNDARY_SPC_NODE", "%10d%10d%10d" % (67, 0, 1), "*END"])])
    check("F-20 restack 은 인클루드 안의 그 밖의 카드(SPC)를 읽지 않고 「읽지 않았습니다」 로 rc 1(제 규칙 그대로 — 12-22 는 세 op 의 것)",
          rc == 1 and "*INCLUDE (left)" in out and "*BOUNDARY_SPC_NODE (manual)" not in out, out[-400:])
    # 같은 실행의 앞 op 이 지은 보간 구속(rbe3 — +x 옆면 절점) — 뒤 restack 이 지운다(-x 쪽 절점 67 … 은 들지 않는다)
    for nl, tag in ((3, "셋"), (2, "둘")):
        layers = RL.restack_yaml("x", "y", nl).split("layers:\n")[1]
        open(os.path.join(d, "rr.yaml"), "w").write(
            "base_model: box.k\noutput: rr%d\noperations:\n  - type: rbe\n    constraints:\n      - part: 1\n        type: rbe3\n        mode: spider\n"
            "        select: direction\n        direction: [1, 0, 0]\n        angle: 45.0\n  - type: restack\n    target_pid: 1\n    direction: z\n    layers:\n%s" %
            (nl, "".join("    " + l + "\n" for l in layers.splitlines())))
        rc, out = RL.run(b, d, "assemble", "rr.yaml")
        o = os.path.join(d, "rr%d.k" % nl)
        has = os.path.exists(o) and block(o, "*CONSTRAINED_INTERPOLATION")
        rc2, out2 = RL.run(b, d, "info", "rr%d.k" % nl, "--strict")
        if nl == 3:
            check("F-10 ★rbe3 → restack %s — 앞 op 이 지은 보간 구속의 지운 절점을 말하고 rc 1 · 파일을 쓰지 않는다(2026-12-23)" % tag,
                  not os.path.exists(o) and rc == 1 and "보간 구속" in out and "지운 절점 77, 88, 99, 110, 121, 132\n" in out, (rc, out[-500:]))
        else:
            check("F-11 rbe3 → restack %s — 같은 자리 새 절점으로 바뀌어 rc 0 · 산출이 --strict 를 지난다" % tag, bool(has) and rc == 0 and rc2 == 0,
                  (rc, rc2, out[-300:], out2[-300:]))

    # merge — 단독 · assemble
    ex = os.path.join(REPO, "examples", "merge")
    three = open(os.path.join(ex, "three_layer.k")).read()
    myaml = open(os.path.join(ex, "merge_test.yaml")).read()
    open(os.path.join(d, "merge_test.yaml"), "w").write(myaml)
    open(os.path.join(d, "three_layer.k"), "w").write(three)
    rc0, out0 = RL.run(b, d, "merge", "merge_test.yaml")
    out_k = os.path.join(d, re.search(r"^output:\s*(\S+)", myaml, re.M).group(1))
    dead = sorted(node_ids(three.splitlines()) - node_ids(lines_of(out_k)))
    add = cards([(k, dead[0], dead[1]) for k in every])
    open(os.path.join(d, "three_layer.k"), "w").write(three.replace("*END", "\n".join(add) + "\n*END", 1))
    rc, out = RL.run(b, d, "merge", "merge_test.yaml")
    head = "\n".join(lines_of(out_k))
    miss = [kw for kw, _l in CARDS if "%s (manual): 지운 노드 " % kw not in head]
    check("F-12 merge — 지운 절점 %d 을 가리키는 열일곱 카드를 덱 머리 목록에 적고 rc 1 · 줄은 그대로(카드가 없으면 rc %d)" % (dead[0], rc0),
          rc == 1 and rc0 == 0 and not miss and holds(out_k, add), (rc0, rc, miss, out[-300:]))

    # replace — 새 상세 메시로 바꾸며 옛 파트의 절점을 지운다
    rb = open(os.path.join(REPO, "examples", "replace_test", "base_model.k")).read()
    y = ("base_model: rb.k\noutput: rb_o\noperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: %s\n    shell_bent: %s\n    prestress: true\n"
         "material:\n  E: 210000.0\n  nu: 0.3\n" % (os.path.join(REPO, "tests", "test_shell_flat.k"), os.path.join(REPO, "tests", "test_shell_bent.k")))
    open(os.path.join(d, "rb.yaml"), "w").write(y)
    open(os.path.join(d, "rb.k"), "w").write(rb)
    rc0, out0 = RL.run(b, d, "assemble", "rb.yaml")
    o = os.path.join(d, "rb_o.k")
    left = node_ids(lines_of(o)) if os.path.exists(o) else set()
    dead, live = sorted(node_ids(rb.splitlines()) - left), sorted(node_ids(rb.splitlines()) & left)
    for f in ("rb_o.k", "rb_o.dynain"):
        if os.path.exists(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    bad = []
    first = rb[:rb.index("*END")].count("\n") + 2   # 넣은 카드의 첫 데이터 줄(1-기반)
    for k in every:
        open(os.path.join(d, "rb.k"), "w").write(rb.replace("*END", "\n".join(cards([(k, dead[0], dead[1])])) + "\n*END", 1))
        rc, out = RL.run(b, d, "assemble", "rb.yaml")
        at = first + next(i for i, l in enumerate(CARDS[k][1]) if "N" in l)
        if not (rc == 1 and not os.path.exists(o) and re.search(r"line %d %s: 지운 절점 .*%d" % (at, re.escape(CARDS[k][0]), dead[0]), out)):
            bad.append((CARDS[k][0], rc, out[-300:]))
    check("F-13 ★replace — 카드마다 rc 1 · 산출 없음 · 카드 · 줄 · 절점(카드가 없으면 rc %d)" % rc0, rc0 == 0 and not bad, bad[:2])
    if live:
        open(os.path.join(d, "rb.k"), "w").write(rb.replace("*END", "\n".join(cards([(0, live[0], live[0])])) + "\n*END", 1))
        rc, out = RL.run(b, d, "assemble", "rb.yaml")
        check("F-14 replace — 남는 절점 %d 만 가리키면 rc 0" % live[0], rc == 0 and os.path.exists(o), out[-300:])
        os.remove(o)
    put(os.path.join(d, "rb_inc.k"), ["*KEYWORD"] + cards([(0, dead[0], dead[0])]) + ["*END"])
    open(os.path.join(d, "rb.k"), "w").write(rb.replace("*END", "*INCLUDE\nrb_inc.k\n*END", 1))
    rc, out = RL.run(b, d, "assemble", "rb.yaml")
    check("F-15 replace — 인클루드 안의 줄이 지운 절점을 가리켜도 rc 1 · 파일 이름", rc == 1 and "지운 절점 %d — rb_inc.k" % dead[0] in out, out[-300:])

    open(os.path.join(d, "rb.k"), "w").write(rb.replace("*END", "\n".join(["*INITIAL_TEMPERATURE_NODE"] + ["%10d      25.0" % dead[0]] * 23) + "\n*END", 1))
    rc, out = RL.run(b, d, "assemble", "rb.yaml")
    check("F-17 replace — 스무 줄까지 적고 나머지는 수로(23줄 · … 외 3줄)", rc == 1 and "카드 23줄이 남는다" in out and out.count(": 지운 절점 ") == 20 and
          "… 외 3줄" in out, out[-300:])
    # 앞 처리(restack · pid_refs: warn)가 이미 말하고 넘긴 줄은 뒤 replace 가 다시 막지 않는다 — 제가 지운 절점만 본다
    e1 = next(l for l in rb.splitlines() if l.split()[:2] == ["1", "2"])
    two = rb.replace(e1, "\n".join("".join("%8d" % v for v in r) for r in ((1, 2, 1, 2, 3, 4, 21, 22, 23, 24), (3, 2, 21, 22, 23, 24, 5, 6, 7, 8))))
    two = two.replace("*ELEMENT_SOLID", "*NODE\n" + "\n".join("%8d%16.6f%16.6f%16.6f" % r for r in (
        (21, 0, 0, 1), (22, 5, 0, 1), (23, 5, 2, 1), (24, 0, 2, 1))) + "\n*ELEMENT_SOLID", 1)
    open(os.path.join(d, "rb.k"), "w").write(two.replace("*END", "\n".join(cards([(0, 21, 21)])) + "\n*END", 1))
    rs = "  - type: restack\n    target_pid: 2\n    direction: z\n    pid_refs: warn\n    layers:\n" + "".join(
        "    " + l + "\n" for l in RL.restack_yaml("x", "y", 3).split("layers:\n")[1].splitlines())
    open(os.path.join(d, "rw.yaml"), "w").write(y.replace("operations:\n", "operations:\n" + rs))
    rc, out = RL.run(b, d, "assemble", "rw.yaml")
    check("F-18 restack(warn) → replace — 앞 처리가 지운 절점 21 의 줄은 그 목록에만 있고 replace 는 막지 않는다(rc 0)",
          rc == 0 and "*INITIAL_TEMPERATURE_NODE (manual): 지운 노드 21" in out and os.path.exists(o), out[-500:])

    # cnrb2solid — 바꾼 CNRB 의 PNODE(절점 1)를 지운다
    bolt = open(os.path.join(REPO, "examples", "cnrb2solid", "bolt_simple.k")).read()
    open(os.path.join(d, "cb.yaml"), "w").write("model: cb.k\noutput: cb_o.k\nE: 200000.0\nPR: 0.3\nRHO: 7.85e-9\nnum_circum_nodes: 8\n")
    open(os.path.join(d, "cba.yaml"), "w").write("base_model: cb.k\noutput: cba_o\noperations:\n  - type: cnrb2solid\n    E: 200000.0\n    PR: 0.3\n"
                                                 "    RHO: 7.85e-9\n    num_circum_nodes: 8\n")
    for cmd, y, o in (("cnrb2solid", "cb.yaml", "cb_o.k"), ("assemble", "cba.yaml", "cba_o.k")):
        o = os.path.join(d, o)
        open(os.path.join(d, "cb.k"), "w").write(bolt.replace("*END", "\n".join(cards([(k, 2, 3) for k in every])) + "\n*END", 1))
        rc0, out0 = RL.run(b, d, cmd, y)
        ok0 = rc0 == 0 and os.path.exists(o)
        if os.path.exists(o):
            os.remove(o)
        bad = []
        for k in every:
            open(os.path.join(d, "cb.k"), "w").write(bolt.replace("*END", "\n".join(cards([(k, 1, 2)])) + "\n*END", 1))
            rc, out = RL.run(b, d, cmd, y)
            if not (rc == 1 and not os.path.exists(o) and re.search(r"line \d+ %s: 지운 절점 1\b" % re.escape(CARDS[k][0]), out)):
                bad.append((CARDS[k][0], rc, out[-300:]))
        put(os.path.join(d, "cb_inc.k"), ["*KEYWORD"] + cards([(0, 1, 2)]) + ["*END"])
        open(os.path.join(d, "cb.k"), "w").write(bolt.replace("*END", "*INCLUDE\ncb_inc.k\n*END", 1))
        rc, out = RL.run(b, d, cmd, y)
        check("F-16 ★%s cnrb2solid — PNODE 1 을 가리키면 카드마다 rc 1 · 산출 없음 · 인클루드 안도 · 남는 절점이면 rc 0" % cmd,
              ok0 and not bad and rc == 1 and "cb_inc.k" in out and not os.path.exists(o), (rc0, out0[-200:], bad[:2], rc, out[-300:]))


def node_ids(L):
    out, on = set(), False
    for l in L:
        if l.startswith("*"):
            on = l.split()[0].upper() == "*NODE"
        elif on and l.strip() and l[0] != "$":
            out.add(int(re.match(r"\s*(\d+)", l).group(1)))
    return out


def delete_cases():
    """절점을 지우는 다섯 길 — (이름, 명령, YAML(x.k → x_o.k), 덱, 지워지는 절점, 남는 절점)"""
    ex = os.path.join(REPO, "examples")
    y_rb = ("base_model: x.k\noutput: x_o\noperations:\n  - type: replace\n    target_pid: 1\n    detail_flat: %s\n    shell_bent: %s\n"
            "material:\n  E: 210000.0\n  nu: 0.3\n" % (os.path.join(REPO, "tests", "test_shell_flat.k"), os.path.join(REPO, "tests", "test_shell_bent.k")))
    bolt = "E: 200000.0\nPR: 0.3\nRHO: 7.85e-9\nnum_circum_nodes: 8\n"
    my = re.sub(r"(?m)^output:.*", "output: x_o.k", re.sub(r"(?m)^model:.*", "model: x.k", open(os.path.join(ex, "merge", "merge_test.yaml")).read()))
    am = "base_model: x.k\noutput: x_o\noperations:\n  - type: merge\n    target_pids: [1, 2, 3]\n    name: M\n    method: vrh\n"
    return [("replace", "assemble", y_rb, os.path.join(ex, "replace_test", "base_model.k"), 9, 1),
            ("cnrb2solid", "cnrb2solid", "model: x.k\noutput: x_o.k\n" + bolt, os.path.join(ex, "cnrb2solid", "bolt_simple.k"), 1, 2),
            ("assemble cnrb2solid", "assemble", "base_model: x.k\noutput: x_o\noperations:\n  - type: cnrb2solid\n" +
             "".join("    %s\n" % l for l in bolt.splitlines()), os.path.join(ex, "cnrb2solid", "bolt_simple.k"), 1, 2),
            ("merge", "merge", my, os.path.join(ex, "merge", "three_layer.k"), 10, 30),
            ("assemble merge", "assemble", am, os.path.join(ex, "merge", "three_layer.k"), 10, 30)]


def delete_run(b, d, cmd, y, src, add, files=()):
    for f in ("x_o.k", "x_o.dynain"):
        if os.path.exists(os.path.join(d, f)):
            os.remove(os.path.join(d, f))
    open(os.path.join(d, "x.k"), "w").write(src.replace("*END", "\n".join(add) + "\n*END", 1) if add else src)
    open(os.path.join(d, "x.yaml"), "w").write(y)
    for n, c in files:
        put(os.path.join(d, n), c)
    return RL.run(b, d, cmd, "x.yaml")


def part_g(b, d):
    print("[G 이월 적용]")
    AC.TMP = d
    _n, e0 = AC.read_deck(os.path.join(AC.EX, "deck.k"))[:2]
    own = AC.pid_nodes(e0)
    many = {}
    for p, ns in own.items():
        for n in ns:
            many.setdefault(n, set()).add(p)
    only = {p: sorted(n for n in ns if many[n] == {p}) for p, ns in own.items()}
    n1, n4, n7 = only[1], only[4], only[7]
    every = range(len(CARDS))
    dd = AC.stage(AC.EX, "g1")
    AC.add_before_end(dd, "\n".join(cards([(k, n1[0], n1[1]) for k in every])) + "\n")
    rc, out, rep = AC.apply_case(b, dd)
    check("G-1 ★고치는 PID 를 가리키지 않는 덱은 받는다 — rc 0(예전엔 ref_unscanned · not_checked)", rc == 0 and rep.get("ok") is True,
          (rc, sorted(AC.kinds(rep)), out[-300:]))
    for pid, n, what in ((4, n4, "바꿔 넣는"), (7, n7, "지우는")):
        bad = []
        for k in every:
            dd = AC.stage(AC.EX, "g2_%d_%d" % (pid, k))
            AC.add_before_end(dd, "\n".join(cards([(k, n[0], n1[0])])) + "\n")
            rc, out, rep = AC.apply_case(b, dd)
            det = AC.details(rep, "node_ref")
            if not (rc == 1 and AC.kinds(rep) == {"node_ref"} and AC.kinds(rep, pid) == {"node_ref"} and CARDS[k][0] + "(" in det and
                    "절점 %d" % n[0] in det and not os.path.exists(os.path.join(dd, "deck_applied.k"))):
                bad.append((CARDS[k][0], rc, AC.kinds(rep), det[:200]))
            shutil.rmtree(dd, ignore_errors=True)
        check("G-2 %s PID %d 의 절점을 가리키면 카드마다 node_ref 하나 · 산출 없음" % (what, pid), not bad, bad[:2])
    bad = []
    for k in every:
        dd = AC.stage(AC.EX, "g3_%d" % k)
        AC.add_before_end(dd, "\n".join(cards([(k, n4[0], n1[0])])) + "\n")
        rc, out, rep = AC.apply_case(b, dd, "model: deck.k\nplan: plan.json\noutput: deck_applied.k\nrebind: geometric\n")
        if not (rc == 1 and AC.kinds(rep) == {"rebind_unsupported"} and AC.kinds(rep, 4) == {"rebind_unsupported"} and
                CARDS[k][0] + "(" in AC.details(rep, "rebind_unsupported") and not os.path.exists(os.path.join(dd, "deck_applied.k"))):
            bad.append((CARDS[k][0], rc, AC.kinds(rep), out[-300:]))
        shutil.rmtree(dd, ignore_errors=True)
    check("G-3 ★rebind: geometric 도 카드마다 거절(rebind_unsupported) — 조용히 잇지 않는다", not bad, bad[:2])
    dd = AC.stage(AC.EX, "g4")
    AC.add_before_end(dd, "*SET_NODE_LIST\n%10d\n%10d\n*CONSTRAINED_INTERPOLATION\n%10d%10d%10d%10d%10d\n%10d%10d\n" % (91, n4[0], 1, n1[0], 123, 0, 1, 91, 123))
    rc, out, rep = AC.apply_case(b, dd)
    check("G-4 ITYP 1 의 독립 절점 세트가 바꿔 넣는 PID 4 의 절점을 품으면 그 세트가 node_ref", rc == 1 and AC.kinds(rep, 4) == {"node_ref"} and
          "*SET_NODE_LIST(" in AC.details(rep, "node_ref"), (rc, rep.get("problems")))
    # ★ITYP 1 × geometric(12-22 검토) — 예전엔 그 세트를 새 조각으로 말없이 다시 썼다(독립 절점과 가중이 바뀐다)
    geo = "model: deck.k\nplan: plan.json\noutput: deck_applied.k\nrebind: geometric\n"

    def ityp1(tag, member, inid=91, kw="*CONSTRAINED_INTERPOLATION", extra="", ndirect=None, cidi=0, ityp="1"):
        dd = AC.stage(AC.EX, tag)
        AC.add_before_end(dd, "*SET_NODE_LIST%s\n%10d\n%10d\n%s%s\n%10d%10d%10d%10d%10s\n%10s%10d\n%s" % (
            "" if ndirect is None else ndirect, 91, member, extra, kw, 1, n1[0], 123, 0, ityp, inid, 123, "%10d\n" % cidi if kw.endswith("_LOCAL") else ""))
        rc, out, rep = AC.apply_case(b, dd, geo)
        return rc, rep, AC.details(rep, "rebind_unsupported"), os.path.exists(os.path.join(dd, "deck_applied.k"))
    bad = []
    for k, (kw, extra, inid, sfx) in enumerate((("*CONSTRAINED_INTERPOLATION", "", 91, None), ("*CONSTRAINED_INTERPOLATION_LOCAL", "", 91, None),
                                                ("*CONSTRAINED_INTERPOLATION", "", 91, "_SMOOTH"),
                                                ("*CONSTRAINED_INTERPOLATION", "*SET_NODE_ADD\n%10d\n%10d\n" % (92, 91), 92, None))):
        rc, rep, det, has = ityp1("g6_%d" % k, n4[0], inid, kw, extra, sfx)
        if not (rc == 1 and not has and "rebind_unsupported" in AC.kinds(rep, 4) and kw + "(" in det and "절점 세트 %d" % inid in det):
            bad.append((k, rc, rep.get("problems")))
    check("G-6 ★ITYP 1 의 독립 절점 세트가 바꿔 넣는 PID 의 절점을 품으면 geometric 도 거절 — 맨 · _LOCAL · _SMOOTH · _ADD 세트", not bad, bad[:2])
    rc, rep, det, has = ityp1("g6r", n4[0], ityp="1.0")
    check("G-6b ITYP 를 「1.0」 으로 써도 1 이다 — 같은 거절", rc == 1 and not has and "절점 세트 91" in det, (rc, rep.get("problems")))
    rc, rep, det, has = ityp1("g7", n1[1])
    rc2, rep2, det2, has2 = ityp1("g7b", n1[1], kw="*CONSTRAINED_INTERPOLATION_LOCAL", extra="*SET_NODE_LIST\n%10d\n%10d\n" % (93, n4[0]), cidi=93)
    check("G-7 그 세트가 고치지 않는 PID 의 절점만 품으면 geometric 은 받는다(rc 0) · `_LOCAL` 의 좌표계 번호는 세트로 읽지 않는다",
          rc == rc2 == 0 and has and has2, (rc, rep.get("problems"), rc2, rep2.get("problems")))
    rc, rep, det, has = ityp1("g8", n4[0], "&sid")
    rc2, rep2, det2, has2 = ityp1("g9", n1[1], "&sid")
    check("G-8 INID 가 `&` — 다시 쓸 절점 세트가 있으면 거절 · 없으면 거절 범위를 넓히지 않는다",
          rc == 1 and not has and "읽지 못했다" in det and rc2 == 0 and has2, (rc, det[:300], rc2, rep2.get("problems")))
    bad = []
    for k, (opt, y, kind) in enumerate((("SEG", None, "node_ref"), ("DSEG", None, "node_ref"), ("SEG", geo, "rebind_unsupported"))):
        dd = AC.stage(AC.EX, "g10_%d" % k)
        AC.add_before_end(dd, "*SET_SEGMENT_GENERAL\n%10d\n%10s%10d%10d%10d%10d\n" % (94, opt, n1[0], n1[1], n1[2], n4[0]))
        rc, out, rep = AC.apply_case(b, dd, y) if y else AC.apply_case(b, dd)
        if not (rc == 1 and AC.kinds(rep, 4) == {kind} and "*SET_SEGMENT_GENERAL(" in AC.details(rep, kind)):
            bad.append((opt, kind, rc, rep.get("problems")))
    check("G-10 *SET_SEGMENT_GENERAL 의 SEG · DSEG 줄이 바꿔 넣는 PID 의 절점을 물면 그 카드를 짚어 거절", not bad, bad[:2])
    bad = []
    for k, dof in enumerate(("9", "-9", "9.0")):
        dd = AC.stage(AC.EX, "g11_%d" % k)
        AC.add_before_end(dd, "*BOUNDARY_PRESCRIBED_MOTION_NODE\n%10d%10s%10d%10d\n%10s%10s%10d%10d%10d\n" % (n4[0], dof, 0, 1, "0.0", "0.0", 0, n1[0], n1[1]))
        rc, out, rep = AC.apply_case(b, dd, geo)
        if not (rc == 1 and "rebind_unsupported" in AC.kinds(rep, 4) and "Card 3(OFFSET" in AC.details(rep, "rebind_unsupported")):
            bad.append((dof, rc, rep.get("problems")))
    check("G-11 ★*BOUNDARY_PRESCRIBED_MOTION_NODE 의 DOF 9 · -9 · 9.0 이면 Card 3 이 딸려 geometric 도 거절", not bad, bad[:2])
    dd = AC.stage(AC.EX, "g5")
    AC.add_before_end(dd, "*INITIAL_TEMPERATURE_NODE\n      &nid      25.0\n")
    rc, out, rep = AC.apply_case(b, dd)
    check("G-5 `&` 절점 칸이 있으면 증명할 수 없어 not_checked", rc == 1 and AC.kinds(rep) == {"not_checked"}, (rc, rep.get("problems")))


def part_h(b, d):
    print("[H 기존 카드 — replace · cnrb2solid · merge 도 rc 1 과 목록(사용자 결정 12-22)]")

    def card(fam, n, m):
        """DN.FAMILIES 의 카드 — 재는 절점 n · 늘 있는 절점(1 · 2 · 5)은 m 으로"""
        k, ls = fam[1], fam[2]
        out = [l.replace("         N", "%10d" % n).replace("       N", "%8d" % n) for l in ls]
        if k in ("*SET_NODE_GENERAL", "*SET_NODE_LIST", "*SET_NODE_LIST_TITLE", "*DATABASE_HISTORY_NODE", "*DEFINE_COORDINATE_NODES", "*SET_SEGMENT", "*SET_SEGMENT_GENERAL"):
            skip = {"*SET_NODE_LIST_TITLE": 2, "*DATABASE_HISTORY_NODE": 0, "*DEFINE_COORDINATE_NODES": 0}.get(k, len(ls) - 1)
            keep = 10 if k in ("*SET_NODE_GENERAL", "*DEFINE_COORDINATE_NODES", "*SET_SEGMENT_GENERAL") else 0
            out[skip:] = [l[:keep] + "".join("%10d" % (n if int(l[i:i + 10]) == n else m) for i in range(keep, len(l), 10)) for l in out[skip:]]
            if k == "*SET_SEGMENT_GENERAL":   # 파트 1 은 merge 가 비운다 — 그 줄은 아래 H-5 에서 따로 잰다
                out = [l for l in out if l.split()[0] != "PART"]
        return [k] + out
    ex, cases, o = os.path.join(REPO, "examples"), delete_cases(), os.path.join(d, "x_o.k")
    my = cases[3][2]

    def go(cmd, y, src, add):
        return delete_run(b, d, cmd, y, src, add)
    for name, cmd, y, path, dead, live in cases:
        src = open(path).read()
        bad, over = [], []
        for fam in DN.FAMILIES:
            rc, out = go(cmd, y, src, card(fam, dead, live))
            if "merge" in name:
                ok = rc == 1 and os.path.exists(o) and re.search(r"\] line \d+ %s \(manual\)" % re.escape(fam[1]), out)
            else:
                ok = rc == 1 and not os.path.exists(o) and re.search(r"line \d+ %s: 지운 절점 %d" % (re.escape(fam[1]), dead), out)
            if not ok:
                bad.append((fam[0], rc, out[-300:]))
            rc, out = go(cmd, y, src, card(fam, live, live))
            if rc != 0 or not os.path.exists(o):
                over.append((fam[0], rc, out[-300:]))
        check("H-1 ★%s — 지운 절점 %d 을 가리키는 기존 카드 열여섯 꼴마다 rc 1 과 그 카드 · 줄" % (name, dead), not bad, bad[:3])
        check("H-2 %s — 같은 카드가 남는 절점 %d 만 가리키면 rc 0" % (name, live), not over, over[:3])
    src = open(os.path.join(ex, "merge", "three_layer.k")).read()
    rc, out = go("merge", my + ("" if my.endswith("\n") else "\n") + "pid_refs: warn\n", src, card(DN.FAMILIES[6], 10, 1))
    seg = lambda pid: ["*SET_SEGMENT_GENERAL", "%10d" % 66, "%10s%10d" % ("PART", pid)]
    got = [go("merge", my, src, seg(p)) for p in (1, 77)]
    check("H-6 merge — 면을 파트로 고른 세트가 비운 PID 를 적으면 그 줄을 말하고 rc 1 · 다른 파트면 rc 0(2026-12-25 — 전엔 세트가 말없이 비었다)",
          got[0][0] == 1 and "*SET_SEGMENT_GENERAL (manual)" in got[0][1] and got[1][0] == 0, [(r, x[-300:]) for r, x in got])
    check("H-3 merge pid_refs: warn — 같은 목록 · rc 0", rc == 0 and "*LOAD_NODE_POINT (manual): 지운 노드 10" in out, out[-400:])
    # cnrb2solid — 두 CNRB 가 한 PNODE 를 쓰면 둘 다 바꿀 때는 매달린 것이 아니고, 하나를 건너뛰면 남는 CNRB 가 매달린다
    bs = open(os.path.join(ex, "cnrb2solid", "bolt_simple.k")).read()
    ya = cases[2][2]
    rc, out = go("assemble", ya, bs, ["*CONSTRAINED_NODAL_RIGID_BODY", "%10d%10d%10d%10d" % (201, 0, 1, 1)])
    rc2, out2 = go("assemble", ya, bs, ["*SET_NODE_LIST", "%10d" % 60, "%10d%10d" % (2, 3),
                                        "*CONSTRAINED_NODAL_RIGID_BODY", "%10d%10d%10d%10d" % (201, 0, 60, 1)])
    check("H-4 바꾸면서 지우는 CNRB 블록은 매달린 것이 아니다(둘 다 바꾸면 rc 0) · 절점이 모자라 건너뛴 CNRB 201 의 PNODE 는 rc 1",
          rc == 0 and rc2 == 1 and "*CONSTRAINED_NODAL_RIGID_BODY: 지운 절점 1" in out2, (rc, out[-300:], rc2, out2[-300:]))
    # 바꾼 CNRB 의 절점 세트가 PNODE 를 멤버로 품으면 — 이 op 은 그 세트를 고치지 않아 없는 절점이 남는다
    i = bs.index("*SET_NODE")
    j = bs.index("*", i + 5)
    rc, out = go("cnrb2solid", cases[1][2], bs[:j].rstrip("\n") + "\n%10d\n" % 1 + bs[j:], [])
    check("H-5 바꾼 CNRB 의 절점 세트가 PNODE 를 품으면 rc 1 · 산출 없음(옛 세트와 새 묶음 세트에 없는 절점이 남는다)",
          rc == 1 and not os.path.exists(o) and "*SET_NODE_LIST_TITLE: 지운 절점 1" in out, out[-300:])


# 이름이 정본 표와 다른 변종 · 조인트 · 보 족 — (키워드, 줄(n 재는 절점 · m 다른 절점 · x 절점이 아닌 칸에 든 수), 보 족인가)
def variants(n, m, x):
    f = lambda *v: "".join("%10s" % c for c in v)
    e = lambda *v: "".join("%8s" % c for c in v)
    return [("*BOUNDARY_SPC_NODE_ID", ["%10d%s" % (x, "clamp"), f(n, 0, 1)], False),
            ("*BOUNDARY_SPC_NODE_BIRTH_DEATH", [f(n, 0, 1), f(x, "1.0")], False),
            ("*BOUNDARY_PRESCRIBED_MOTION_NODE_ID", ["%10d%s" % (x, "push"), f(n, 3, 0, x)], False),
            ("*BOUNDARY_PRESCRIBED_MOTION_NODE", [f(m, 9, 0, x), f("0.0", "0.0", 0, m, n)], False),
            ("*CONSTRAINED_JOINT_SPHERICAL_LOCAL", [f(m, n, m, m, m, m, x), f(x, 0)], False),
            ("*CONSTRAINED_JOINT_REVOLUTE_ID", ["%10d%s" % (x, "hinge"), f(m, m, m, n)], False),
            ("*CONSTRAINED_JOINT_REVOLUTE_FAILURE", [f(m, m, n, m), f(x, "1.0"), f("1.0", "1.0")], False),
            ("*CONSTRAINED_SPOTWELD_NEWOPT", [f(m, n, "0.0")], False),
            ("*ELEMENT_MASS_MATRIX", [e(9001, n, x), f(x), f(x), f(x)], False),
            ("*ELEMENT_BEAM", [e(9001, 77, m, n, 0)], True),
            ("*ELEMENT_DISCRETE", [e(9001, 77, n, m)], True),
            ("*ELEMENT_SEATBELT", [e(9001, 77, m, n, x)], True)]


# 정본 표에 이름이 없지만 절점 칸이 있는 카드(표 ⑤ — `noderefs::findLoose` 의 `outsideCard`) — (키워드, 절점이 n 인 줄, 절점은 m 이고 다른 정수 칸이 x 인 줄)
def outside(n, m, x):
    f = lambda *v: "".join("%10s" % c for c in v)
    e = lambda *v: "".join("%8s" % c for c in v)
    inertia, tensor = f("0.0", "0.0", "0.0", "1.0"), [f("1.0", "0.0", "0.0", "1.0", "0.0", "1.0"), f("0.0")]
    long_in = f("0.0", "0.0", "0.0", "1.0", 1)
    return [
        # 안전띠의 별개 카드 다섯 — 예전엔 줄의 정수를 다 봤다
        ("*ELEMENT_SEATBELT_ACCELEROMETER", [f(5001, m, n, m, 0)], [f(x, m, m, m, x)]),
        ("*ELEMENT_SEATBELT_RETRACTOR", [f(5001, n, 5002, 5003), f("0.0", "0.0", 5004)], [f(x, m, x, x, x), f("0.0", x, x, x)]),
        ("*ELEMENT_SEATBELT_SLIPRING", [f(5001, 5002, 5003, "0.1", n)], [f(x, x, x, "0.1", m, "0.0", "0.0", m), f(5, x, 12, "0.0", "", x, x)]),
        ("*ELEMENT_SEATBELT_SLIPRING", [f(5001, 5002, 5003, "0.1", m), f("0.0", 0, 12), f(5004, 5002, 5003, "0.1", m, "0.0", "0.0", n)], [f(x, x, x, "0.1", m)]),
        # 요소 번호 12 · 21 인 둘째 정의 — 덧카드의 DIRECT(0 · 12 · 21)와 같은 자리다. 다섯째 칸(SBRNID)이 있으면 Card 1 이다
        ("*ELEMENT_SEATBELT_SLIPRING", [f(5001, 5002, 5003, "0.1", m), f(5004, 5005, 12, "0.1", n)], [f(5001, 5002, 5003, "0.1", m), f(5, x, 21, "0.0", "", x, x)]),
        ("*ELEMENT_SEATBELT_SENSOR", [f(5001, 1, 0), f(n, 1, "0.1", "0.0")], [f(x, 1, x), f(m, x, "0.1", "0.0"), f(x, 2, 0), f(x, "0.1", "0.0")]),
        ("*ELEMENT_SEATBELT_SENSOR", [f(5001, 3, 0), f("1.0"), f(5002, 4, 0), f(m, n, "9.0", "0.1")], [f(x, 3, 0), f(x)]),
        ("*ELEMENT_SEATBELT_PRETENSIONER", None, [f(x, 1, x, x, x, x), f(x, "0.0", x, "1.0")]),
        # 구속 · 정의
        ("*DEFINE_VECTOR_NODES", [f(5001, m, n)], [f(x, m, m)]),
        ("*DEFINE_VECTOR_NODES_TITLE", ["v1", f(5001, m, m), "v2", f(5002, n, m)], [f(x), f(x, m, m), f("v", x, x), f(x, m, m)]),
        ("*DEFINE_SD_ORIENTATION", [f(5001, 2, "0.0", "0.0", "0.0", m, n)], [f(x, 0, "1.0", "0.0", "0.0", x, x)]),
        ("*DEFINE_COORDINATE_VECTOR", [f(5001, "1.0", "0.0", "0.0", "0.0", "1.0", "0.0", n)], [f(x, "1.0", "0.0", "0.0", "0.0", "1.0", "0.0", m)]),
        ("*DEFINE_COORDINATE_NODES_TITLE", ["a", f(5001, m, m, m), "b", f(5002, m, m, n)], ["a", f(x, m, m, m), "b", f(x, m, m, m)]),
        ("*DEFINE_TRANSFORMATION", [f(5001), f("TRANSL2ND", m, n, "1.0")], [f(x), f("ROTATE", x, x, "10.0"), f("TRANSL", x, 0, 0)]),
        ("*CONSTRAINED_RIVET", [f(m, n, "0.0")], [f(m, m, x)]),
        ("*CONSTRAINED_RIVET_ID", [f(5001), f(n, m)], [f(x), f(m, m)]),
        ("*CONSTRAINED_SHELL_TO_SOLID", [f(n, 5001)], [f(m, x)]),
        ("*CONSTRAINED_NODE_INTERPOLATION", [f(m, 6), f(m, "1.0", m, "1.0", m, "1.0", m, "1.0"), f(m, "1.0", n, "1.0")], [f(m, 1), f(m, x)]),
        ("*CONSTRAINED_MULTIPLE_GLOBAL", [f(5001), f(1), f(m, 1, "1.0"), f(2), f(m, 1, "1.0"), f(n, 1, "-1.0")], [f(x), f(1), f(m, 1, x)]),
        ("*CONSTRAINED_GENERALIZED_WELD_CROSS_FILLET", [f(5001, 0, 0, 0, 2), f("1.0"), f(m, m, 0), f(m, n, 0)], [f(x, x, 0, 0, 1), f(x), f(m, m, x)]),
        ("*CONSTRAINED_GENERALIZED_WELD_COMBINED_ID", [f(5009), f(5001, 0, 0, 0, 2), f("1.0"), f(m, m), f("1.0"), f(n, m)], [f(x), f(x, x, 0, 0, 1), f(x), f(m, m)]),
        ("*CONSTRAINED_GENERALIZED_WELD_BUTT", None, [f(x, x, 0, 0), f(x)]),
        ("*CONSTRAINED_SPLINE", [f(5001, "0.1"), f(m, 0), f(n, 0)], [f(x, "0.1"), f(m, x)]),
        # 요소
        ("*ELEMENT_PLOTEL", [e(5001, m, n)], [e(x, m, m)]),
        ("*ELEMENT_PLOTEL", [e(5001, n, 12345678)], [e(x, m, 12345678)]),
        ("*ELEMENT_INERTIA", [e(5001, n, 0), f("1.0")], [e(x, m, x), f(x)]),
        ("*ELEMENT_DISCRETE_SPHERE", [f(m, 5001, "1.0", "1.0", "1.0", 1, m), f("0.0"), f(n, 5001)], [f(m, x, x, "1.0", "1.0", 1, m), f(x)]),
        # 세그먼트 하중 · 열 경계 · 절점 하중의 따라가는 힘
        ("*BOUNDARY_CONVECTION_SEGMENT", [f(m, m, n, m), f(5001, "1.0", 5001, "1.0")], [f(m, m, m, m), f(x, "1.0", x, "1.0")]),
        ("*BOUNDARY_RADIATION_SEGMENT", [f(m, m, m, n, 1), f(5001, "1.0")], [f(m, m, m, m, x), f(x, "1.0")]),
        ("*BOUNDARY_FLUX_SEGMENT", [f(m, m, m, m), f(5001, "1.0", "1.0", "1.0", "1.0", 0, 2), f("0.0", "0.0"), f(n, m, m, m), f(5001)],
         [f(m, m, m, m), f(x, "1.0", "1.0", "1.0", "1.0", 0, 1), f(x)]),
        ("*LOAD_SEGMENT", [f(5001, "1.0", "0.0", m, m, m, n)], [f(x, "1.0", x, m, m, m, m), f(x, "1.0", "0.0", m, m, m, m)]),
        ("*LOAD_SEGMENT", [f(5001, "1.0", "0.0", m, m, m, m, m), f(m, n)], [f(x, "1.0", "0.0", m, m, m, m, m), f(m, m, m)]),
        ("*LOAD_SEGMENT_ID", [f(5009, "seg"), f(5001, "1.0", "0.0", n, m, m, m)], [f(x, "seg", "", x), f(x, "1.0", "0.0", m, m, m, m)]),
        ("*LOAD_SEGMENT_NONUNIFORM", [f(5001, "1.0"), f(m, m, m, n), f("1.0")], [f(x, "1.0", "0.0", "0.0", x), f(m, m, m, m), f(x)]),
        ("*LOAD_NODE_POINT", [f(m, 4, 5001, "1.0", 0, m, n, m)], [f(m, 3, x, "1.0", x, x, x, x)]),
        ("*LOAD_RIGID_BODY", [f(5001, 8, 5001, "1.0", 0, n, m, m)], [f(1, 3, x, "1.0", x, x, x, x)]),
        ("*LOAD_NODE_SET", [f(5001, -4, 5001, "1.0", 0, m, m, n)], [f(x, 1, x, "1.0", x)]),
        # 센서 · 강체 벽 · 강체의 기준 절점
        ("*SENSOR_DEFINE_NODE", [f(5001, n, m, 0)], [f(x, m, 0, x)]),
        ("*TERMINATION_NODE", [f(n, 1, "1.0")], [f(m, 1, x)]),
        ("*INTERFACE_SPRINGBACK_LSDYNA", [f(5001, 0), f("OPTCARD", 0), f(m, "0.0"), f(n, "7.0")], [f(x, x), f("OPTCARD", x, x), f(m, "0.0", "0.0")]),
        ("*INTERFACE_SPRINGBACK_EXCLUDE", None, ["BOUNDARY_SPC_NODE", f(x)]),
        ("*INITIAL_DETONATION", [f(1, "0.0", "0.0", "0.0", "0.0", 0), f(-1), f("1.0", "1.0", "0.0", "0.0", "0.0", n)],
         [f(x, "0.0", "0.0", "0.0", "0.0", x), f(-1), f("1.0", x, "0.0", "0.0", "0.0", m)]),
        ("*INITIAL_DETONATION_GEOMETRY", None, [f(-1, 0), f(1, x, x, x, x, x)]),
        ("*RIGIDWALL_PLANAR_ORTHO", [f(5001, 0), f("0.0"), f("0.1"), f(m, n)], [f(x, x), f("0.0"), f("0.1"), f(m, m, "1.0")]),
        ("*RIGIDWALL_PLANAR_FORCES", [f(5001, 0), f("0.0"), f(0, 0, m, m, n, m)], [f(x, x), f(x), f(x, x, m, m, m, m)]),
        ("*RIGIDWALL_PLANAR", None, [f(x, x, x), f(x, x, x)]),
        ("*CONSTRAINED_NODAL_RIGID_BODY_SPC", [f(5001, 0, 5002, m), f(2, 0, 0, n)], [f(x, x, 5002, m), f(1, x, x, x)]),
        # 깃발 칸을 실수로 적은 꼴 — CMO 는 매뉴얼 표의 형부터 F 다. 예전엔 정수로만 읽어 그 줄의 절점을 놓쳤다
        ("*CONSTRAINED_NODAL_RIGID_BODY_SPC", [f(5001, 0, 5002, m), f("2.0", 0, 0, n)], [f(x, x, 5002, m), f("1.0", x, x, x)]),
        ("*CONSTRAINED_NODAL_RIGID_BODY_SPC", [f(5001, 0, 5002, m), f("-2.", 0, 0, n)], [f(x, x, 5002, m), f("2.5", x, x, x)]),
        ("*CONSTRAINED_NODAL_RIGID_BODY_SPC", [f(5001, 0, 5002, m), f("2.0E+00", 0, 0, n)], [f(x, x, 5002, m), f("-1.0", x, x, x)]),
        ("*PART_INERTIA", ["pa", f(5001, 1, 1), f("0.0", "0.0", "0.0", "1.0", "1.0")] + tensor + [f("1.0"), "pb", f(5002, 1, 1), inertia + f("0.0", n)] + tensor,
         ["pa", f(5001, 1, 1), f("0.0", "0.0", "0.0", "1.0", "1.0")] + tensor + [f(x)]),
        ("*DEFINE_SD_ORIENTATION", [f(5001, "2.0", "0.0", "0.0", "0.0", m, n)], [f(x, "0.0", "1.0", "0.0", "0.0", x, x)]),
        ("*BOUNDARY_PRESCRIBED_MOTION_NODE", [f(m, "9.0", 0, 5001), f("0.0", "0.0", 0, m, n)], [f(m, "3.0", 0, x)]),
        ("*CONSTRAINED_NODAL_RIGID_BODY_INERTIA", [f(5001, 0, 5002, m), inertia + f(0, n)] + tensor, [f(x, x, 5002, m), inertia + f(0, m, x), f(x), f(x)]),
        ("*CONSTRAINED_NODAL_RIGID_BODY_TITLE_INERTIA", ["", f(5001, 0, 5002, m), long_in] + tensor + [f(1), "b", f(5003, 0, 5002, n), inertia] + tensor,
         ["a", f(x, x, 5002, m), long_in] + tensor + [f(x)]),
        ("*PART_INERTIA", ["pa", f(5001, 1, 1), inertia + f(0, n)] + tensor, ["pa", f(5001, 1, 1), inertia + f(0, m, x), f(x), f(x)]),
        ("*PART_INERTIA", ["pa", f(5001, 1, 1), long_in] + tensor + [f("1.0"), "pb", f(5002, 1, 1), inertia + f(0, n)] + tensor, ["pa", f(5001, 1, 1), long_in] + tensor + [f(x)])]


def part_i(b, d):
    print("[I 12-22 검토가 찾은 자리]")
    open(os.path.join(d, "box.yaml"), "w").write(RL.BOX)
    RL.run(b, d, "generate", "box", "box.yaml")
    cases, o = delete_cases(), os.path.join(d, "x_o.k")
    rs = ("restack", "restack", RL.restack_yaml("x.k", "x_o.k", 3).replace("pid_refs: warn\n", ""), os.path.join(d, "box.k"), 67, 1)

    def go(case, add, src=None, more="", files=()):
        return delete_run(b, d, case[1], case[2] + more, src or open(case[3]).read(), add, files)

    def said(out, kw, dead):   # 그 카드를 지운 절점의 자리로 말하나
        return re.search(r"line \d+ %s(: 지운 절점 %d\b| \(manual\))" % (re.escape(kw), dead), out) is not None

    # ★restack 이 rc 1 로 막던 변종 · 조인트 · 보 족을 네 길도(D2 — 읽기는 noderefs::findLoose 하나)
    for case in cases + [rs]:
        name, dead, live = case[0], case[4], case[5]
        mass_rule = "merge" in name or name == "restack"   # 이 둘은 질량 카드를 제 규칙(어느 칸이든 · 「집중질량을 층에 나눌 수 없다」)으로도 본다
        bad, over = [], []
        for k, (kw, ls, elem) in enumerate(variants(dead, live, 5000)):
            rc, out = go(case, [kw] + ls)
            if elem and name == "merge":   # 단독 merge 는 남는 요소가 쓰는 절점을 지우지 않는다 — 매달릴 것이 없다
                ok = rc == 0 and dead in node_ids(open(o).read().splitlines())
            else:
                ok = rc == 1 and said(out, kw, dead) and os.path.exists(o) == mass_rule
            if not ok:
                bad.append((kw, rc, out[-300:]))
            if mass_rule and kw.startswith("*ELEMENT_MASS"):
                continue
            kw, ls, _e = variants(live, live, dead)[k]
            rc, out = go(case, [kw] + ls)
            if rc != 0 or not os.path.exists(o):
                over.append((kw, rc, out[-300:]))
        check("I-1 ★%s — 변종 · 조인트 · 보 족 열두 꼴이 지운 절점 %d 을 가리키면 rc 1 과 그 카드(단독 merge 의 보 족은 절점이 남는다)" % (name, dead), not bad, bad[:3])
        check("I-2 %s — 그 번호가 절점이 아닌 칸(ID · LCID · RPS · CID · SBRID · BIRTH)에 있으면 rc 0" % name, not over, over[:3])
        # 파트 ID 카드 · 좌표 조인트에는 절점 칸이 없다
        rc, out = go(case, ([] if mass_rule else ["*ELEMENT_MASS_PART", "%8d%16.4f" % (dead, 1.0)]) + ["*CONSTRAINED_JOINT_COOR_SPHERICAL", "%10d%10d" % (dead, 0),
                            "*CONSTRAINED_JOINT_STIFFNESS_GENERALIZED", "%10d%10d%10d" % (dead, 1, 1)])
        check("I-3 %s — 절점 칸이 없는 카드(*ELEMENT_MASS_PART · 좌표 조인트 · 조인트 강성)는 막지 않는다" % name,
              rc == 0 and not re.search(r"지운 (절점|노드) \d", out), out[-300:])
        bad = []
        for add, kw in ((["*INITIAL_TEMPERATURE_NODE", "      &nid      25.0"], "*INITIAL_TEMPERATURE_NODE"),
                        (["*CONSTRAINED_JOINT_SPHERICAL", "%10d      &nid" % live], "*CONSTRAINED_JOINT_SPHERICAL"),
                        (["*ELEMENT_BEAM", "%8d%8d%8d    &nid%8d" % (9001, 77, live, 0)], "*ELEMENT_BEAM"),
                        (["*LOAD_SEGMENT", "%10d%10s%10s%10d%10d%10s" % (5000, "1.0", "0.0", live, live, "&nid")], "*LOAD_SEGMENT"),
                        (["*AIRBAG_INTERACTION", "%10d%10d%10s%10s%10d" % (5000, 5001, "1.0", "1.0", dead)], "*AIRBAG_INTERACTION"),
                        (["*DATABASE_TRACER_ALE", "%10s%10d%10d" % ("0.0", 0, dead)], "*DATABASE_TRACER_ALE")):
            rc, out = go(case, add)
            if not (rc == 0 and out.count("[WARN] %s: 절점 칸을 읽지 못한 줄 1(%s)" % (name.split()[-1], kw)) == 1):
                bad.append((kw, rc, out[-300:]))
        check("I-4 ★%s — 매개변수 칸 · 읽지 않는 카드는 rc 0 이되 「절점 칸을 읽지 못한 줄 1(카드)」 한 줄" % name, not bad, bad[:3])
        far = 198 if name == "restack" else live   # restack 은 1 이 비운 PID 이기도 해, 읽지 않는 카드의 1 을 PID 쪽에서 말한다
        rc, out = go(case, ["*AIRBAG_INTERACTION", "%10d%10d%10s%10s%10d" % (5000, 5001, "1.0", "1.0", far),
                            "*LOAD_SEGMENT", "%10s%10s%10s" % ("&lc", "1.0", "0.0") + "%10d" % far * 4])
        check("I-5 %s — 읽지 않는 카드라도 지운 절점과 무관하면 말하지 않는다" % name, rc == 0 and "읽지 못한 줄" not in out, out[-300:])

    # 표 ⑤ — 절점 칸은 rc 1 로 막고 다른 칸은 보지 않는다(12-22 둘째 검토 — 안전띠 다섯은 ID · 표지 칸이 헛 rc 1 이었고 나머지는 말이 없었다)
    for case in cases + [rs]:
        name, dead, live = case[0], case[4], 198 if case[0] == "restack" else case[5]
        assembler = "merge" in name or name == "restack"
        base = delete_run(b, d, case[1], case[2], open(case[3]).read(), [])[1].count("읽지 못한 줄")
        bad, over = [], []
        for k, (kw, hit, _m) in enumerate(outside(dead, live, 5000)):
            if hit is not None:
                rc, out = go(case, [kw] + hit)
                if name == "merge" and kw.startswith("*ELEMENT_"):   # 남는 요소 카드가 쓰는 절점은 지우지 않는다
                    ok = rc == 0 and dead in node_ids(open(o).read().splitlines())
                else:
                    ok = rc == 1 and said(out, kw, dead) and os.path.exists(o) == assembler
                if not ok:
                    bad.append((k, kw, rc, out[-300:]))
            rc, out = go(case, [kw] + outside(live, live, dead)[k][2])
            if rc != 0 or not os.path.exists(o) or out.count("읽지 못한 줄") != base:
                over.append((k, kw, rc, out[-300:]))
        check("I-30 ★%s — 표 ⑤ 의 카드가 지운 절점 %d 을 가리키면 rc 1 과 그 카드" % (name, dead), not bad, bad[:3])
        check("I-31 ★%s — 그 번호가 절점이 아닌 칸(ID · 표지 · 곡선 · 세트)에 있으면 rc 0 이고 말이 없다" % name, not over, over[:3])
        # 하중 점의 NID 와 M2 가 다 지운 절점 — 두 표가 한 줄을 나눠 읽는다
        rc, out = go(case, ["*LOAD_NODE_POINT", "%10d%10d%10d%10s%10d%10d%10d%10d" % (dead, 4, 5001, "1.0", 0, live, dead, live)])
        got = {x or y for x, y in re.findall(r"가리키는 카드 (\d+)줄|못 옮긴 것 (\d+) 건", out)}
        check("I-34 ★%s — 한 줄의 두 절점 칸이 다 지운 절점이어도 그 줄은 한 번만 센다" % name, rc == 1 and got == {"1"}, (rc, got, out[-400:]))

    # LONG=Y — 칸 20(replace · restack · assemble merge 는 이 덱을 받지 않는다)
    f = lambda *v: "".join("%20s" % c for c in v)
    for case in cases[1:4]:
        dead, live, L = case[4], case[5], long_deck(open(case[3]).read())
        rc0, out0 = go(case, [], L)
        bad = []
        for kw, bad_row, good_row in (("*INITIAL_TEMPERATURE_NODE", f(dead, "25.0"), f(live, "25.0")), ("*CONSTRAINED_SPOTWELD", f(live, dead), f(live, live)),
                                      ("*BOUNDARY_SPC_NODE", f(dead, 0, 1), f(live, 0, 1)), ("*CONSTRAINED_JOINT_SPHERICAL", f(live, dead), f(live, live))):
            rc, out = go(case, [kw, bad_row], L)
            rc2, out2 = go(case, [kw, good_row], L)
            if not (rc == 1 and said(out, kw, dead) and rc2 == 0):
                bad.append((kw, rc, rc2, out[-300:]))
        check("I-6 ★%s — LONG=Y 덱의 카드를 20 칸으로 읽는다(카드가 없으면 rc %d)" % (case[0], rc0), rc0 == 0 and not bad, bad[:2] or out0[-300:])

    # merge — 합치는 파트와 무관한 낱 절점은 남는다(D3 — 예전 단독 merge 는 요소가 안 쓰는 절점을 다 지웠다)
    for case in cases[3:]:
        src = open(case[3]).read().replace("*NODE\n", "*NODE\n%8d%16.6f%16.6f%16.6f\n" % (900, 50, 50, 50), 1)
        bad = []
        for add in ([], ["*LOAD_NODE_POINT", "%10d%10d%10d%10.1f" % (900, 3, 5000, 1.0)], ["*DATABASE_HISTORY_NODE", "%10d" % 900],
                    ["*CONSTRAINED_INTERPOLATION", "%10d%10d%10d%10d%10d" % (1, 900, 123, 0, 0), "%10d%10d" % (30, 123)],
                    ["*SET_NODE_LIST", "%10d" % 77, "%10d%10d" % (30, 31), "*CONSTRAINED_NODAL_RIGID_BODY", "%10d%10d%10d%10d" % (901, 0, 77, 900)]):
            rc, out = go(case, add, src)
            left = node_ids(open(o).read().splitlines()) if os.path.exists(o) else set()
            if not (rc == 0 and 900 in left and case[4] not in left and "지운 노드" not in out):
                bad.append((add[:1], rc, 900 in left, out[-300:]))
        check("I-7 ★%s — 합치는 파트와 무관한 낱 절점 900(하중 · 이력 · 보간 · PNODE)은 남고 rc 0 · 지운 요소의 안쪽 절점 %d 은 지운다" % (case[0], case[4]), not bad, bad[:2])
    rc, out = go(cases[3], ["*SET_NODE_LIST", "%10d" % 77, "%10d%10d" % (10, 30), "*BOUNDARY_SPC_NODE", "%10d%10d%10d" % (10, 0, 1)])
    check("I-8 merge 의 세트 · SPC 줄은 merge 의 말로(「restack 이 지운 중간면」 이 아니다)", rc == 1 and "중간면" not in out and out.count("지운 노드 10 을(를) 가리킵니다") >= 2,
          out[-400:])

    # cnrb2solid — 한 블록에 정의가 둘 이상(D4)
    bs = open(cases[1][3]).read()
    i = bs.index("*CONSTRAINED_NODAL")
    j = bs.index("*", i + 5)
    r = lambda *v: "".join("%10d" % c for c in v)
    small = "*SET_NODE_LIST\n%s\n%s\n" % (r(60), r(6, 7, 8))   # 절점이 모자라 건너뛰는 묶음

    def multi(kw, ls):
        return bs[:i] + "\n".join([kw] + ls) + "\n" + small + bs[j:]
    P = "*CONSTRAINED_NODAL_RIGID_BODY"
    rc, out = go(cases[1], [], multi(P, [r(200, 0, 1, 1), r(201, 0, 1, 1)]))
    check("I-9 ★한 블록의 두 정의를 다 바꾸면 블록이 사라진다(Converted 2)", rc == 0 and "Converted 2 CNRB" in out and block(o, P) is None, out[-300:])
    bad = []
    for case, more, conv in ((cases[1], "", 1), (cases[2], "    target_pid: 200\n", 1)):
        rc, out = go(case, [], multi(P, ["$ first", r(200, 0, 1, 1), "$ second", r(201, 0, 60, 5), r(202, 0, 60, 6)]), more)
        if not (rc == 0 and "Converted %d CNRB" % conv in out and block(o, P) == [r(201, 0, 60, 5), r(202, 0, 60, 6)]):
            bad.append((case[0], rc, os.path.exists(o) and block(o, P), out[-300:]))
    check("I-10 ★바꾼 정의의 줄만 지운다 — 건너뛴 정의 · target_pid 로 고르지 않은 정의는 키워드와 함께 남는다", not bad, bad)
    rc, out = go(cases[2], [], multi(P, [r(200, 0, 60, 5), r(201, 0, 1, 1)]), "    target_pid: 201\n")
    check("I-11 target_pid 가 둘째 정의만 고르면 둘째만 바꾼다(첫째 줄은 그대로)", rc == 0 and "Converted 1 CNRB" in out and block(o, P) == [r(200, 0, 60, 5)], out[-300:])
    rc, out = go(cases[1], [], multi(P, [r(200, 0, 1, 1), r(201, 0, 60, 1)]))
    check("I-12 남는 둘째 정의가 지운 PNODE 1 을 가리키면 rc 1 · 산출 없음", rc == 1 and not os.path.exists(o) and "%s: 지운 절점 1" % P in out, out[-300:])
    T = P + "_TITLE"
    rc, out = go(cases[1], [], multi(T, ["bolt a", r(200, 0, 1, 1), "bolt b", r(201, 0, 60, 5)]))
    ok = rc == 0 and block(o, T) == ["bolt b", r(201, 0, 60, 5)]
    rc, out = go(cases[1], [], multi(T, ["", r(200, 0, 1, 1)]))
    check("I-13 `_TITLE` 은 제목과 카드가 한 벌 — 둘째 벌이 제목과 함께 남고 · 빈 제목 줄도 제목이다", ok and rc == 0 and "Converted 1 CNRB" in out, out[-300:])
    I = P + "_SPC_INERTIA"
    one_set = lambda pid, nsid, ircs: [r(pid, 0, nsid, 0), "%10.1f%10d%10d" % (1.0, 0, 0), "%10.1f%10.1f%10.1f%10.1f%10d" % (50, 50, 5, 1, ircs), "%10.1f" % 1.0 * 6,
                                      "%10.1f" % 0.0 * 6] + (["%10.1f" % 0.0 * 6] if ircs else [])
    rc, out = go(cases[1], [], multi(I, one_set(200, 1, 1) + one_set(201, 60, 0)))
    check("I-14 옵션 카드도 한 벌씩 센다(SPC 1 · INERTIA 3 · IRCS = 1 이면 4) — 둘째 벌만 남는다", rc == 0 and block(o, I) == one_set(201, 60, 0),
          (rc, os.path.exists(o) and block(o, I), out[-300:]))
    V = P + "_OVERRIDE"
    rc, out = go(cases[1], [], multi(V, [r(200, 0, 1, 1), r(1, 2, 0)]))
    rc2, out2 = go(cases[1], [], multi(V, [r(200, 0, 1, 1), r(1, 2, 0), r(201, 0, 60, 5)]))
    check("I-15 `_OVERRIDE` — Card 7 하나는 그 정의의 것 · 경계를 단정할 수 없으면 rc 1 · 산출 없음",
          rc == 0 and rc2 == 1 and not os.path.exists(o) and "정의가 둘 이상" in out2, (rc, rc2, out[-200:], out2[-300:]))
    shell = ["*ELEMENT_SHELL", "".join("%8d" % v for v in (99, 1, 1, 2, 3, 4))]
    rc, out = go(cases[1], shell)
    rc2, out2 = go(cases[1], ["*INCLUDE", "ci.k"], more="flatten_includes: true\n", files=[("ci.k", ["*KEYWORD"] + shell)])
    check("I-16 지울 PNODE 를 셸이 절점으로 쓰면 rc 1 · 산출 없음 · 펼친 덱이면 원래 파일의 줄(예전엔 셸이 없는 절점을 문 덱을 rc 0 으로 냈다)",
          rc == rc2 == 1 and not os.path.exists(o) and "요소 1 개가 절점으로 쓴다" in out and "절점으로 쓴다(첫째 line 3 — ci.k)" in out2, (out[-300:], out2[-300:]))

    # 글 — 펼친 덱의 줄 · 같은 번호를 두 번 적지 않는다 · 인클루드 말
    bad = []
    for case in cases[:3]:
        dead, src = case[4], open(case[3]).read()
        inc = [("ci.k", ["*KEYWORD", "*INITIAL_TEMPERATURE_NODE", "%10d%10s" % (dead, "25.0")])]
        at = src[:src.index("*END")].count("\n") + 4   # *INCLUDE · 이름 줄 다음 카드의 데이터 줄(주 덱 1-기반)
        rc, out = go(case, ["*INCLUDE", "ci.k", "*CONSTRAINED_SPOTWELD", "%10d%10d" % (dead, dead)], src, "flatten_includes: true\n", inc)
        if not (rc == 1 and re.search(r"line 3 \*INITIAL_TEMPERATURE_NODE: 지운 절점 %d — ci\.k$" % dead, out, re.M) and
                re.search(r"line %d \*CONSTRAINED_SPOTWELD: 지운 절점 %d$" % (at, dead), out, re.M)):
            bad.append((case[0], rc, at, out[-400:]))
    check("I-17 flatten_includes — 원래 파일의 이름과 줄로 말하고 · 한 줄에 두 번 든 절점은 한 번 적는다", not bad, bad[:2])
    inc = [("ci.k", ["*KEYWORD", "*BOUNDARY_SPC_NODE", "%10d%10d%10d" % (10, 0, 1)])]
    rc, out = go(cases[4], ["*INCLUDE", "ci.k"], files=inc)
    rc2, out2 = go(cases[3], ["*INCLUDE", "ci.k"], files=inc)
    check("I-18 assemble merge — 인클루드의 지운 노드는 읽었다고 · 단독 merge 는 다 읽지 않았다고 말한다",
          rc == 1 and "(인클루드 ci.k 의 줄 번호)" in out and "비운 PID·지운 요소를 가리키는 자리는 읽지 않았습니다(지운 노드를 가리키는 자리는 읽었습니다)" in out and
          rc2 == 1 and "비운 PID·지운 요소·지운 노드를 가리키는 자리는 읽지 않았습니다 —" in out2, (rc, out[-500:], rc2, out2[-300:]))

    # 조인트의 JID · 모터 곡선 번호는 절점이 아니다 — 예전 restack 은 지운 번호와 같으면 새 층 노드 번호로 고쳐 썼다(rc 0)
    K = "*CONSTRAINED_JOINT_REVOLUTE_ID_MOTOR"
    motor = lambda n: ["%10d%s" % (67, "motor"), r(n, 2, 3, 4), "%10.1f%10d%10d" % (1.0, 67, 0)]
    two = rs[:2] + (RL.restack_yaml("x.k", "x_o.k", 2).replace("pid_refs: warn\n", ""),) + rs[3:]
    rc, out = go(two, [K] + motor(67))
    got = block(o, K) if os.path.exists(o) else []
    n = int(got[1][:10]) if len(got) == 3 else 0
    check("I-19 ★restack 은 조인트의 절점 칸만 새 층 노드로 옮긴다(JID · 모터의 곡선 번호 67 은 그대로)", rc == 0 and n not in (0, 67) and got == motor(n), (rc, got, out[-300:]))

    # 표 ⑤ 의 카드도 같은 자리의 새 절점으로 번호만 옮긴다(ID 칸의 67 은 그대로)
    row = lambda n: [r(67, n, 1)]
    rc, out = go(two, ["*DEFINE_VECTOR_NODES"] + row(67))
    got = block(o, "*DEFINE_VECTOR_NODES") if os.path.exists(o) else []
    n = int(got[0][10:20]) if len(got) == 1 else 0
    check("I-32 ★restack 둘로 — *DEFINE_VECTOR_NODES 의 절점 칸만 새 층 노드로 옮긴다", rc == 0 and n not in (0, 67) and got == row(n), (rc, got, out[-300:]))

    # 하중 점의 NID 와 따라가는 힘의 M1 … M3 은 한 줄이다 — 옮길 수 있는 칸은 함께 옮기고, 「빼지 않았다」 고 말한 줄을 빼지 않는다(2026-12-22 재확인 X1 —
    # 앞서 고친 판은 줄을 통째로 빼면서 그렇게 말했고, pid_refs: warn 이면 하중 없는 덱이 rc 0 이었다)
    P = "*LOAD_NODE_POINT"
    force = lambda nid, m1: ["%10d%10d%10d%10s%10d%10d%10d%10d" % (nid, 4, 1, "1.0", 0, m1, 1, 2)]

    def new_node(case, n):   # 지운 절점 n 과 같은 자리의 새 층 노드
        go(case, ["*DEFINE_VECTOR_NODES"] + row(n))
        return int(block(o, "*DEFINE_VECTOR_NODES")[0][10:20])
    new = {n: new_node(two, n) for n in (67, 68)}
    bad = []
    for more in ("", "pid_refs: warn\n"):
        for nid, m1 in ((67, 68), (1, 68), (67, 2)):
            rc, out = go(two, [P] + force(nid, m1), more=more)
            got = block(o, P) if os.path.exists(o) else None
            if not (rc == 0 and got == force(new.get(nid, nid), new.get(m1, m1)) and "빼지 않았습니다" not in out):
                bad.append((more, nid, m1, rc, got, out[-300:]))
    check("I-35 ★restack 둘로 — 하중 점의 NID 와 M1 이 지운 절점이면 둘 다 새 층 노드로 옮기고 줄이 남는다", not bad and 67 not in new.values(), bad[:2])
    rc, out = go(rs, [P] + force(67, 68), more="pid_refs: warn\n")
    check("I-36 ★restack 셋으로(옮길 자리 없음) — NID 가 사라진 하중 줄은 뺐다고만 말한다", rc == 0 and block(o, P) in (None, []) and "하중을 걸 노드가 사라졌습니다" in out and
          "빼지 않았습니다" not in out, (rc, block(o, P), out[-400:]))
    # 두께로 네 요소인 판을 둘로 — 가운데 면(133 ~)은 새 절점과 같은 자리, 나머지 안쪽 면(67 ~)은 옮길 자리가 없다
    open(os.path.join(d, "box4.yaml"), "w").write(RL.BOX.replace("box.k", "box4.k").replace("nz: 2", "nz: 4"))
    RL.run(b, d, "generate", "box", "box4.yaml")
    four = two[:3] + (os.path.join(d, "box4.k"),) + two[4:]
    new4 = new_node(four, 133)
    bad = []
    for more, want in (("", 1), ("pid_refs: warn\n", 0)):
        rc, out = go(four, [P] + force(133, 67), more=more)
        got = block(o, P) if os.path.exists(o) else None
        if not (rc == want and got == force(new4, 67) and "빼지 않았습니다" in out):
            bad.append((more, rc, got, out[-400:]))
    check("I-37 ★NID 는 옮길 수 있고 M1 은 없으면 — NID 만 옮긴 줄이 남고 M1 을 말한다(rc 1 · pid_refs: warn 이면 0)", not bad and new4 not in (0, 133), bad[:2])

    # 세트의 제목 줄이 비어 있어도 제목이다 — 예전엔 SID 줄을 제목으로 버리고 절점 줄을 SID 로 읽어 CNRB 를 건너뛰었다
    bs = open(cases[1][3]).read()
    bs = re.sub(r"(?m)^(\*SET_NODE_LIST)_TITLE\n.*\n", r"\1_TITLE\nBolt\n", bs)
    res = []
    for title in ("Bolt", ""):
        rc, out = go(cases[1], [], bs.replace("_TITLE\nBolt\n", "_TITLE\n%s\n" % title))
        res.append((rc, open(o).read().replace("_TITLE\n%s\n" % title, "_TITLE\nT\n") if os.path.exists(o) else out[-300:]))
    check("I-33 ★cnrb2solid — 세트 제목이 비어도 제목이 있는 덱과 같은 산출(rc 0)", "_TITLE\nBolt\n" in bs and res[0][0] == 0 and res[0] == res[1],
          (res[0][0], res[1][0], res[1][1][-300:]))


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="nlc_")
    try:
        for name, part in (("a", part_a), ("b", part_b), ("c", part_c), ("d", part_d), ("e", part_e), ("f", part_f), ("g", part_g), ("h", part_h),
                           ("i", part_i)):
            d = os.path.join(root, name)
            os.makedirs(d)
            try:
                part(b, d)
            except Exception as exc:  # noqa: BLE001 — 옛 판에서 산출이 없어도 나머지 절을 잰다
                check("%s 절이 끝까지 돈다" % name.upper(), False, repr(exc))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    print("%s %d (OK %d)" % ("FAIL" if FAILS else "ALL PASS —", len(FAILS) if FAILS else len(OKS), len(OKS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
