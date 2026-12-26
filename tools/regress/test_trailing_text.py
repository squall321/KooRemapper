#!/usr/bin/env python3
# 고정 칸 카드 뒤의 글(`$ 강철, 상온` · 80 칸 뒤의 메모)이 카드를 읽는 데 끼어들지 않는지 카탈로그의 모든 op 으로 재는 회귀 시험
"""카드 뒤의 글과 쉼표 줄의 판정 (2026-12-26 · 미룬 결함 90 · 69).

왜 이 시험이 있나.

  쉼표가 든 카드 줄은 자유 형식이다. 그런데 그 판정이 자리마다 `find(',')` 이라, 고정 칸 카드 뒤에 붙은 글의 쉼표(`…       0.3  $ 강철, 상온`)도 자유 형식으로
  보았다. 첫 칸이 「1  7.85E-9 …  $ 강철」 이 되어 재질 · 파트 · 섹션을 못 찾거나(rc 1), 말없이 틀린 덱을 냈다 — `cleanup-nodes` 가 절점을 다 지우고,
  `extract-surface` · `cnrb2solid` 의 새 파트가 남의 섹션 · 재질을 가리키고, `elform` 이 ELFORM 을 바꾸지 않았다(모두 rc 0). 80 칸 뒤의 글도 같았다(LS-DYNA 는
  80 칸 뒤를 읽지 않는다 — Vol_I 2-27).
  칸보다 좁게 띄어 쓴 요소 줄(`     5    1    5    6 …`)은 뒤에 빈칸이 80 칸까지 붙으면 칸으로 잘라 다른 절점을 이은 요소로 읽었다(`wrap` 의 응력이 틀리고 rc 0,
  `export_solver` 는 「절점 칸이 빈 요소」 로 rc 1).

무엇을 보나.
  A 카탈로그의 모든 op — 사례 덱의 수로 된 카드 줄마다 글을 붙여도 산출이 같다(글만 다르다). 글의 꼴 셋: `$` 뒤 쉼표 · 80 칸 뒤 쉼표 · `$` 뒤 쉼표 없음
  B 쉼표로 적은 카드는 뒤에 글이 있어도 쉼표 카드다 — `*PARAMETER` 의 「R   x, 3.0」 도
  C 칸보다 좁게 띄어 쓴 요소 줄 뒤의 빈칸 — 솔리드 한 줄 꼴 · 두 줄 꼴 · 셸 · 두께 셸 · 20 절점, 내보내기

usage: test_trailing_text.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_newline_matrix as nlm                             # noqa: E402  사례 폴더 · 픽스처 · 사전 단계의 표를 같이 쓴다

BIN = ""
FAILS = []
FORMS = [("$ 뒤 쉼표", 0, "  $ zq, zq"), ("80 칸 뒤 쉼표", 80, "  zq, zq"), ("$ 뒤 쉼표 없음", 0, "  $ zq zq")]
NUMBERS = re.compile(r"^[\s0-9.eEdD+\-]*[0-9][\s0-9.eEdD+\-]*$")
# 글을 붙일 수 없는 op — 까닭을 적은 것만 뺀다
SKIP = {
    "stcx_fullangle_drop": "외부 클러스터 제출",
    "postprocess": "외부 클러스터 예약",
    "apply_carryover_plan": "입력 덱의 바이트를 계획의 deck.sha256 이 고정한다",
    "deck_variants": "입력 덱의 바이트를 기저의 base_deck_sha256 이 고정한다",
    "foldsurface": "덱을 읽지 않는다",
    "refshell": "덱을 읽지 않는다",
}
MACHINE = {"stepforge_fragment.k"}                            # 기계가 짓는 고정폭 조각 — 계약이 글을 받지 않는다(거절한다)


def check(name, ok, detail=""):
    print("  %-104s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[:400]))


def annotate(path, col, text):
    """수로만 된 카드 줄 뒤에 글을 붙인다 — 글 카드(제목 · 파일 이름 · 변수 이름)는 두고. 붙인 줄 수를 돌려준다."""
    out, n, kw = [], 0, ""
    for ln in path.read_bytes().decode("utf-8", "replace").split("\n"):
        cr = ln.endswith("\r")
        s = ln[:-1] if cr else ln
        if s.startswith("*"):
            kw = s.split()[0].upper()
        elif kw and not kw.startswith(("*PARAMETER", "*INCLUDE", "*TITLE", "*COMMENT", "*KEYWORD")) and s[:1] != "$" and NUMBERS.match(s):
            s = s.ljust(col) + text
            n += 1
        out.append(s + ("\r" if cr else ""))
    path.write_bytes("\n".join(out).encode("utf-8"))
    return n


def matrix():
    sys.path.insert(0, nlm.CORE)
    from kooremapper_core.argbuild import build_command
    env = dict(os.environ)
    if nlm.gmsh_path():
        env["KOOREMAPPER_GMSH"] = nlm.gmsh_path()
    ops = json.load(open(nlm.CATALOG, encoding="utf-8"))["operations"]
    for name in sorted(set(SKIP) - {o["name"] for o in ops}):
        check("A %s — SKIP 에 있는데 카탈로그에 없다" % name, False)
    root = Path(tempfile.mkdtemp(prefix="ttext_"))
    try:
        for o in ops:
            name, folder, args = o["name"], nlm.resolve_folder(o.get("example_folder")), (o.get("example") or {}).get("args")
            if name in SKIP:
                continue
            seen = []
            for how, col, text in [("", 0, "")] + FORMS:
                d = root / name                                # 같은 폴더 이름 — 산출에 적히는 길이 같다
                shutil.rmtree(d, ignore_errors=True)
                d.mkdir()
                if folder and os.path.isdir(folder):
                    nlm.stage(name, folder, str(d))
                if name in nlm.PREP:
                    nlm.run_op(BIN, str(d), nlm.PREP[name][0], env)
                if name == "modelmeta":                        # 사례가 가리키는 덱은 생성물이다
                    shutil.copy2(os.path.join(nlm.REPO, "examples/cclip/gen_board.yaml"), d / "gen_board.yaml")
                    nlm.run_op(BIN, str(d), ["generate", "box", "gen_board.yaml"], env)
                shutil.rmtree(d / "materials", ignore_errors=True) if name != "matdb" else None
                n = sum(annotate(p, col, text) for p in sorted(d.iterdir())
                        if text and p.suffix.lower() in (".k", ".key", ".dyn", ".dynain") and p.name not in MACHINE)
                built = build_command(name, args or {}, d)
                rc, out = nlm.run_op(BIN, str(d), built.argv, env)
                made = {}                                      # 폴더의 모든 파일 — 입력 덱도 글을 떼면 같다
                for p in d.iterdir():
                    if not p.is_file():
                        continue
                    raw = p.read_bytes().decode("utf-8", "replace")
                    if text:
                        raw = raw.replace(text, "")
                    # 덱 · 넣은 조각의 해시를 적은 기록 줄은 다르다 — 입력 파일이 다르다
                    made[p.name] = [x.rstrip() for x in raw.split("\n") if "sha" not in x and "Date:" not in x and "place_fragment-record" not in x]
                seen.append((how, n, rc, made, out))
            base = seen[0]
            for how, n, rc, made, out in seen[1:]:
                if not n:                                      # 사례에 덱이 없는 op(generate · battery …)
                    continue
                diff = sorted(k for k in set(base[3]) | set(made) if base[3].get(k) != made.get(k))
                why = "rc %d → %d · %s" % (base[2], rc, " / ".join(x.strip() for x in out.splitlines() if "ERROR" in x)[:200])
                for k in diff[:1]:
                    a, b = base[3].get(k) or [], made.get(k) or []
                    why += " · %s 줄 %d → %d · %s" % (k, len(a), len(b), next(("「%s」 → 「%s」" % (x[:80], y[:80]) for x, y in zip(a, b) if x != y), ""))
                check("A %s — %s(글 붙인 줄 %d)" % (name, how, n), rc == base[2] and not diff, why)
    finally:
        shutil.rmtree(root, ignore_errors=True)


# ── 작은 덱 ─────────────────────────────────────────────────────────────────
CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]


def run(files, *args):
    d = tempfile.mkdtemp(prefix="ttext_")
    try:
        for n, t in files.items():
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write(t)
        p = subprocess.run([BIN, *args], cwd=d, capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout + p.stderr, {n: open(os.path.join(d, n), encoding="utf-8", errors="replace").read() for n in os.listdir(d) if n not in files}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def meta(deck):
    rc, out, made = run({"a.k": deck, "c.yaml": "model: a.k\ndetect: false\n"}, "modelmeta", "c.yaml")
    js = [json.loads(t) for n, t in made.items() if n.endswith("_modelmeta.json")]
    return rc, out, js[0] if js else {}


def c(*v, w=10):
    return "".join("%*s" % (w, x) for x in v)


def deck(elements, section="*SECTION_SOLID\n" + c(1, 1), mat="*MAT_ELASTIC\n" + c(1, "7.85E-9", 210000, 0.3), nodes=None, head="*KEYWORD"):
    node = nodes or "".join("%8d%16.4f%16.4f%16.4f\n" % (i, *p) for i, p in enumerate(CUBE, 1))
    return "%s\n*NODE\n%s*PART\np\n%s\n%s\n%s\n%s\n*END\n" % (head, node, c(1, 1, 1), section, mat, elements)


def comma_cards():
    hexa = "*ELEMENT_SOLID\n" + c(1, 1, 1, 2, 3, 4, 5, 6, 7, 8, w=8)
    for how, line in (("쉼표 카드", "1, 7.85E-9, 210000, 0.3"), ("쉼표 카드 뒤 $ 글", "1,7.85E-9,210000,0.3  $ 강철, 상온"), ("고정 칸 뒤 $ 글", c(1, "7.85E-9", 210000, 0.3) + "  $ 강철, 상온"),
                      ("고정 칸 · 80 칸 뒤의 글", (c(1, "7.85E-9", 210000, 0.3)).ljust(80) + "강철, 상온")):
        rc, out, m = meta(deck(hexa, mat="*MAT_ELASTIC\n" + line))
        got = ((m.get("model") or {}).get("materials") or {}).get("1") or {}
        check("B-1 재질 — %s: E · nu · 밀도" % how, rc == 0 and (got.get("E"), got.get("nu"), got.get("rho")) == (210000, 0.3, 7.85e-09), (rc, got))
    for how, line in (("「R x, 5000」", "R x, 5000."), ("「R   x, 5000」", "R   x, 5000."), ("고정 칸 뒤 글", "R x           5000.  $ 하중, 최대")):
        text = "*KEYWORD\n*PARAMETER\n%s\n" % line + deck(hexa, mat="*MAT_ELASTIC\n" + c(1, "7.85E-9", "&x", 0.3)).split("\n", 1)[1]
        rc, out, made = run({"a.k": text, "c.yaml": "model: a.k\ntarget: openradioss\noutput: o.k\nreport: o.json\n"}, "export_solver", "c.yaml")
        rows = [x.split() for x in made.get("o.k", "").split("*MAT_ELASTIC", 1)[-1].split("\n")[1:3]]
        check("B-2 *PARAMETER %s — OpenRadioss 로 낸 재질의 E 가 5000 이다" % how, rc in (0, 3) and any(len(x) > 2 and x[0] == "1" and float(x[2]) == 5000 for x in rows), (rc, rows, out[-300:]))


def narrow():
    """칸보다 좁게 띄어 쓴 요소 줄 — 뒤의 빈칸이 읽기를 바꾸지 않는다."""
    five = lambda *v: "".join("%5d" % x for x in v)
    shells = "*SECTION_SHELL\n" + c(1, 2) + "\n" + c(0.5, 0.5, 0.5, 0.5)
    forms = {
        "솔리드 한 줄": ("*ELEMENT_SOLID", [five(1, 1, *range(1, 9))], None),
        "솔리드 두 줄": ("*ELEMENT_SOLID", ["%5d%5d" % (1, 1), five(*range(1, 9), 0, 0)], None),
        "두께 셸": ("*ELEMENT_TSHELL", [five(1, 1, *range(1, 9))], "*SECTION_TSHELL\n" + c(1, 1)),
        "셸 · 뒤 칸 0": ("*ELEMENT_SHELL", [five(1, 1, 1, 2, 3, 4, 0, 0, 0, 0)], shells),
        "셸": ("*ELEMENT_SHELL", [five(1, 1, 1, 2, 3, 4)], shells),
    }
    for name, (kw, rows, section) in forms.items():
        seen = []
        for pad in (0, 80, 90):
            text = kw + "\n" + "\n".join(r.ljust(pad) for r in rows)
            rc, out, m = meta(deck(text, **({"section": section} if section else {})))
            part = (m.get("parts") or [{}])[0]
            seen.append((rc, part.get("n_elems"), part.get("mass"), part.get("volume")))
        check("C-1 %s — 빈칸이 없을 때 · 80 칸 · 90 칸이 같은 질량이다" % name, seen[0][0] == 0 and seen[0][2] and seen[1] == seen[0] == seen[2], seen)
    # 칸에 맞춘 줄의 빈 칸은 그대로 빈 칸이다(칸 자리가 뜻을 갖는다)
    rc, out, m = meta(deck("*ELEMENT_SHELL\n" + (c(1, 1, 1, 2, 3, 4, w=8) + " " * 16 + c(0, 0, w=8)).ljust(80), section=shells))
    check("C-2 칸에 맞춘 셸 줄 — N5 · N6 이 비고 N7 · N8 이 0 이어도 같은 셸이다", rc == 0 and (m.get("parts") or [{}])[0].get("mass") is not None, (rc, out[-200:]))
    for target, line in (("abaqus", r"^1,\s*1,\s*2,\s*3,\s*4,\s*5,\s*6,\s*7,\s*8\s*$"), ("gmsh", r"^1( \d+)* 1 2 3 4 5 6 7 8\s*$")):
        rc, out, made = run({"a.k": deck("*ELEMENT_SOLID\n" + five(1, 1, *range(1, 9)).ljust(80)), "c.yaml": "model: a.k\ntarget: %s\noutput: o.x\nreport: o.json\n" % target}, "export_solver", "c.yaml")
        check("C-3 내보내기 %s — 좁은 줄 뒤에 빈칸이 80 칸까지 붙어도 요소가 나간다" % target, rc in (0, 3) and re.search(line, made.get("o.x", ""), re.M) is not None, (rc, out[-300:]))


def main():
    global BIN
    if len(sys.argv) < 2:
        print("usage: test_trailing_text.py <KooRemapper 바이너리>")
        return 2
    BIN = os.path.abspath(sys.argv[1])
    print("[카드 뒤의 글 · 쉼표 줄의 판정]")
    comma_cards()
    narrow()
    matrix()
    if FAILS:
        print("\nFAIL %d" % len(FAILS))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
