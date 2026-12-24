#!/usr/bin/env python3
# 새 곡선을 내는 op(load · matswap · cnrb2spring)이 덱의 곡선 · 표 · 함수 번호를 다시 내지 않는지 보는 회귀 시험
"""`load` 가 새 곡선 LCID 를 `*DEFINE_CURVE_TITLE` 의 LCID **위로** 내는가.

왜 이 시험이 있나 (2026-10-16).

  `ld_findMaxCurveId` 가 `*DEFINE_CURVE_TITLE` 의 **제목줄을 LCID 줄로** 읽었다. 제목이 글자면 읽기가
  실패해 그 곡선의 LCID 를 못 셌고, 새 곡선이 그 번호를 **다시** 냈다 — 재현: 덱의
  `*DEFINE_CURVE_TITLE` LCID 1 옆에 load 가 `*DEFINE_CURVE` LCID 1 을 또 냈다(rc 0). 같은 LCID 가 둘이면
  LS-DYNA 는 키워드 단계에서 멈춘다. `ld_findMaxSetSegmentId` 가 2026-09-28 에 고친 것과 **같은 맹점**이고,
  같은 파일의 `mw_scanMaxId`(matswap)는 이미 건넌다 — 그 규약을 옮겼다.

무엇을 보나(덱 `two_hex_2part.k` 의 PID 2 윗면에 압력 하나).
  A 주 덱의 `*DEFINE_CURVE_TITLE` LCID 1(제목은 글자) → 새 LCID 2
  B 숫자로 시작하는 제목(`999 ramp`) LCID 1 → 새 LCID 2 (옛 판은 제목을 999 로 읽었다)
  C 제목 없는 `*DEFINE_CURVE` LCID 5 → 새 LCID 6 (바뀌지 않는 갈래)
  D 인클루드 안의 `*DEFINE_CURVE_TITLE` LCID 7 → 새 LCID 8 (인클루드 커서도 같은 스캐너다)

곡선 · 표 · 함수는 번호를 나눠 쓴다(2026-12-23 · Vol_I 17-98 · 17-116). 네 자리 모두 `*DEFINE_CURVE*` 만 세어 표 8 번이 있는 덱에 곡선 8 번을 냈다(rc 0).
  E ~ H load — 표 · 함수 · 2차원 표(제목 · 인클루드 · 폭이 다른 LONG 칸) 위로
  I matswap(단독 · assemble) — 번들 곡선이 표 번호 위로 · J cnrb2spring — 고정 번호대가 표와 겹치면 rc 1

usage: test_curve_title_ids.py <KooRemapper 바이너리>
"""
import os
import re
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


def curve(lcid, title=None):
    kw = "*DEFINE_CURVE_TITLE" if title is not None else "*DEFINE_CURVE"
    return ([kw] + ([title] if title is not None else []) +
            ["%10d" % lcid, "%20.6f%20.6f" % (0.0, 0.0), "%20.6f%20.6f" % (1.0, 1.0)])


def lcids(path):
    """산출 덱의 곡선 LCID 목록(제목줄을 건너뛴 첫 데이터 줄)."""
    L = open(path, encoding="utf-8", errors="replace").read().splitlines()
    out = []
    for i, l in enumerate(L):
        u = l.strip().upper()
        if not u.startswith("*DEFINE_CURVE"):
            continue
        skip = 1 if "_TITLE" in u else 0
        for d in L[i + 1:]:
            if d.startswith("*"):
                break
            if not d.strip() or d.lstrip().startswith("$"):
                continue
            if skip:
                skip -= 1
                continue
            out.append(int(re.match(r"\s*(-?\d+)", d).group(1)))
            break
    return out


YAML = ("base_model: deck.k\noutput: out\noperations:\n"
        "  - type: load\n    loads:\n      - part: 2\n        mode: pressure\n        value: 1.0\n"
        "        direction: [0, 0, 1]\n        select: direction\n        angle: 45.0\n"
        "        curve:\n          - [0.0, 0.0]\n          - [0.001, 1.0]\n")


def others(binary, base, k):
    """I · J — load 말고 새 곡선을 내는 op 셋."""
    table = ["*DEFINE_TABLE", "%10d" % 40, "%20.6f" % 0.0] + curve(5)
    bundle = os.path.join(REPO, "materials", "rubber.k")
    d = tempfile.mkdtemp(prefix="cti_")
    try:
        def put(name, lines):
            open(os.path.join(d, name), "w", encoding="utf-8").write("\n".join(lines) + "\n")

        def run(*a):
            r = subprocess.run([binary, *a], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
            return r.returncode, r.stdout + r.stderr
        put("deck.k", base[:k + 1] + table + base[k + 1:])
        shutil.copy(bundle, os.path.join(d, "rubber.k"))
        put("m.yaml", ["model: deck.k", "output: ms.k", "swaps:", "  - bundle: rubber.k", "    pid: 1"])
        put("a.yaml", ["base_model: deck.k", "output: asm", "operations:", "  - type: matswap", "    pid: 1", "    bundle: rubber.k"])
        for label, args, out in (("I matswap 단독", ("matswap", "m.yaml"), "ms.k"), ("I assemble 의 matswap", ("assemble", "a.yaml"), "asm.k")):
            rc, text = run(*args)
            got = lcids(os.path.join(d, out)) if rc == 0 else []
            check("%s — 번들 곡선은 표 40 번 위로(41)" % label, rc == 0 and [x for x in got if x != 5] == [41], (rc, got, text[-300:]))
        # I — 이미 정수 상한인 번호 위로는 내지 않는다(12-24 — 예전엔 넘쳐서 LCID -2147483648 을 썼다 · rc 0). matswap 은 이미 이렇게 멈춘다
        for kind, block in (("표", ["*DEFINE_TABLE", "%10d" % 2147483647, "%20.6f" % 0.0] + curve(5)), ("곡선", curve(2147483647))):
            put("top.k", base[:k + 1] + block + base[k + 1:])
            put("t.yaml", YAML.replace("deck.k", "top.k").replace("output: out", "output: top_out").splitlines())
            rc, text = run("assemble", "t.yaml")
            check("I load — %s 번호가 상한이면 rc 1 · 산출 없음 · 그 번호를 말한다" % kind,
                  rc == 1 and not os.path.exists(os.path.join(d, "top_out.k")) and "2147483647" in text, (rc, text[-300:]))
        # J — 고정 번호대(card_id_start 990001 ~)의 곡선이 표와 겹치면 곡선끼리 겹칠 때와 같이 거절한다
        bolt = open(os.path.join(REPO, "examples", "cnrb2spring", "two_plate_bolt.k"), encoding="utf-8").read().splitlines()
        b = next(i for i, l in enumerate(bolt) if l.upper().startswith("*KEYWORD"))
        cfg = ["output: sp.k", "axis: z", "gap: 0.1", "k_engage: 1.0e5", "k_axial: 1.0e7", "k_rot: 1.0e7", "curve_range: 1.0", "target_pids: [1201]",
               "node_id_start: 90000001", "elem_id_start: 9900001", "card_id_start: 990001"]
        put("free.k", bolt)
        put("free.yaml", ["model: free.k"] + cfg)
        rc, text = run("cnrb2spring", "free.yaml")
        ids = lcids(os.path.join(d, "sp.k")) if rc == 0 else []
        check("J cnrb2spring — 겹치지 않으면 그대로 쓴다", rc == 0 and len(ids) > 0, (rc, text[-300:]))
        if ids:
            os.remove(os.path.join(d, "sp.k"))
            put("hit.k", bolt[:b + 1] + ["*DEFINE_TABLE", "%10d" % ids[0], "%20.6f" % 0.0] + curve(5) + bolt[b + 1:])
            put("hit.yaml", ["model: hit.k"] + cfg)
            rc, text = run("cnrb2spring", "hit.yaml")
            check("J cnrb2spring — 표 %d 번과 겹치면 rc 1 · 산출 없음" % ids[0], rc == 1 and not os.path.exists(os.path.join(d, "sp.k")) and str(ids[0]) in text, (rc, text[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    base = open(os.path.join(REPO, "examples", "disconnect", "two_hex_2part.k"),
                encoding="utf-8").read().splitlines()
    k = next(i for i, l in enumerate(base) if l.upper().startswith("*KEYWORD"))
    cases = [
        ("A 제목 있는 곡선(글자 제목)", curve(1, "existing ramp"), {}, 2),
        ("B 숫자로 시작하는 제목", curve(1, "999 ramp"), {}, 2),
        ("C 제목 없는 곡선", curve(5), {}, 6),
        ("D 인클루드 안의 제목 있는 곡선", ["*INCLUDE", "curves.k"],
         {"curves.k": "\n".join(["*KEYWORD"] + curve(7, "include ramp") + ["*END"]) + "\n"}, 8),
        ("E 표 8 번(곡선 7 번이 뒤따른다)", ["*DEFINE_TABLE", "%10d" % 8, "%20.6f" % 0.0] + curve(7), {}, 9),
        ("F 함수 12 번", ["*DEFINE_FUNCTION", "%10d%s" % (12, " ramp"), "f(t)=t"], {}, 13),
        ("F 함수 12 번에 붙은 제목(칸 10 뒤가 숫자다)", ["*DEFINE_FUNCTION", "%10d%s" % (12, "34 deg ramp"), "f(t)=t"], {}, 13),
        ("G 제목 있는 2차원 표 21 번 · 인클루드", ["*INCLUDE", "tab.k"],
         {"tab.k": "\n".join(["*KEYWORD"] + curve(3) + ["*DEFINE_TABLE_2D_TITLE", "77 rates", "%10d" % 21, "%20.6f%20d" % (0.0, 3), "*END"]) + "\n"}, 22),
        ("H LONG 칸으로 적은 표 30 번", ["*DEFINE_TABLE_2D +", "%20d" % 30, "%20.6f%20d" % (0.0, 5)] + curve(5), {}, 31),
    ]
    for label, extra, files, want in cases:
        print("[%s]" % label)
        d = tempfile.mkdtemp(prefix="cti_")
        try:
            open(os.path.join(d, "deck.k"), "w", encoding="utf-8").write(
                "\n".join(base[:k + 1] + extra + base[k + 1:]) + "\n")
            for name, body in files.items():
                open(os.path.join(d, name), "w", encoding="utf-8").write(body)
            open(os.path.join(d, "c.yaml"), "w", encoding="utf-8").write(YAML)
            r = subprocess.run([binary, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True,
                               timeout=300, encoding="utf-8", errors="replace")
            out = os.path.join(d, "out.k")
            if not check("%s — rc 0" % label, r.returncode == 0 and os.path.exists(out),
                         (r.stdout + r.stderr)[-300:]):
                continue
            got = lcids(out)
            before = set(lcids(os.path.join(d, "deck.k")))
            new = [x for x in got if x not in before]
            check("%s — 새 LCID %d" % (label, want), new == [want], "산출 LCID=%s" % got)
        finally:
            shutil.rmtree(d, ignore_errors=True)
    others(binary, base, k)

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
