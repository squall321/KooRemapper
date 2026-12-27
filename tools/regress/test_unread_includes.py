#!/usr/bin/env python3
# 덱을 읽는 op 이 읽지 않은 인클루드를 말하는지 보는 회귀 시험 — *INCLUDE_TRANSFORM · 못 찾은 파일 · 주 덱만 보는 op 의 맨 *INCLUDE
"""읽지 않은 인클루드는 말한다(2026-12-26 · 미룬 결함 [85]).

왜 이 시험이 있나.

  `*INCLUDE_TRANSFORM` 은 번호와 자리를 바꿔 끌어오는 카드라 어느 op 도 따라가지 않는다. 새 번호를 내는 op 은 그것을 말하고 덱을 나누는 op 은
  거절하는데, 메시를 주 덱에서만 읽는 op(map · strain · squeeze …) · 제어 카드를 고치는 op(database · stabilize …) · 그림 op 스물둘은 말없이
  rc 0 이었다 — map 은 그 부품을 평평한 자리에 둔 채 덱을 냈다. 맨 `*INCLUDE` 로 끌어온 메시 · 같은 제어 카드도 그랬다.
  strip 의 거절 글은 지울 키워드를 「남길 키워드 … 조용히 빠진다」 로 거꾸로 말했다(그쪽은 test_flatten_includes.py E-4 · E-5).

무엇을 보나.
  S ★카탈로그의 모든 op — 사례가 읽는 덱 하나마다 `*INCLUDE_TRANSFORM` 을 넣고 돌린다. 그 카드를 말하거나 거절해야 한다(새 op 도 여기서 걸린다).
    말하고 지나가면 rc 0 그대로이고, 인클루드가 없는 덱에서는 조용하다
  E ★사례가 닿지 않는 길 — matswap 의 위치 인자 꼴(번들) · assemble 의 replace(상세 메시 · 기준 셸) · generate-var 의 기준 메시 · map 의 고리 prestress
  P ★맨 `*INCLUDE` — 그 op 이 다루는 카드가 그 안에 있으면 파일과 카드 이름을 말하고, 다른 카드뿐이면 조용하다 · 못 찾은 파일도 말한다.
    그림 op 은 맨 `*INCLUDE` 를 읽으므로 조용하다. strain 의 산출은 바이트까지 그대로다

usage: test_unread_includes.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_newline_matrix as nlm  # noqa: E402 — 사례 폴더를 차리는 길(stage · PREP · run_op)

sys.path.insert(0, nlm.CORE)
from kooremapper_core.argbuild import build_command  # noqa: E402

FAILS, OKS = [], []
REPO = Path(nlm.REPO)
i10 = lambda *v: "".join("%10s" % x for x in v)
MOVED = ["*INCLUDE_TRANSFORM", "moved.k", i10(900000, 900000, 9000, 9000, 9000, 9000, 9000), i10(9000), i10("1.0", "1.0", "1.0", "1.0"), i10(0)]
NODES = ["*NODE"] + ["%8d%16g%16g%16g" % (9000001 + i, x, y, z) for i, (x, y, z) in enumerate(
    [(0, 0, 50), (1, 0, 50), (1, 1, 50), (0, 1, 50), (0, 0, 51), (1, 0, 51), (1, 1, 51), (0, 1, 51)])]
FAR = NODES + ["*ELEMENT_SOLID", "%8d%8d" % (9000001, 9001) + "".join("%8d" % (9000001 + i) for i in range(8)),
               "*PART", "far", i10(9001, 9001, 9001), "*SECTION_SOLID", i10(9001, 1), "*MAT_ELASTIC", i10(9001, "7.85E-09", "210000.0", "0.3")]
OTHER = ["*DEFINE_CURVE", i10(9009), "%20s%20s" % ("0.0", "0.0"), "%20s%20s" % ("1.0", "1.0")]
# 덱을 읽지 않는 op — 새 op 은 여기 적거나 S 를 지나야 한다
NO_DECK = {"generate", "generate-var", "battery", "foldsurface", "refshell", "stcx_fullangle_drop", "postprocess", "relaxjudge"}
# 덱의 sha256 을 고정한다 — 카드를 넣은 덱은 다른 덱이라 그 까닭으로 먼저 거절한다(인클루드 거절은 test_deck_variants · test_apply_carryover_plan 이 본다)
PINNED = {"deck_variants", "apply_carryover_plan"}


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))


def add(path, card, files=()):
    """첫 *END 앞에 카드를 넣고(덱의 개행을 따른다) 끌어올 파일을 옆에 둔다."""
    raw = Path(path).read_bytes()
    nl = b"\r\n" if b"\r\n" in raw[:4000] else b"\n"
    lines = raw.split(nl)
    at = next((i for i, l in enumerate(lines) if l.strip().upper().startswith(b"*END")), len(lines))
    lines[at:at] = [x.encode() for x in card]
    Path(path).write_bytes(nl.join(lines))
    for name, body in files:
        (Path(path).parent / name).write_text("\n".join(["*KEYWORD"] + body + ["*END"]) + "\n")


class Runner:
    def __init__(self, binary):
        self.binary, self.env = binary, dict(os.environ, OMP_NUM_THREADS="2")
        g = nlm.gmsh_path()
        if g:
            self.env["KOOREMAPPER_GMSH"] = g
        self.has_gmsh = bool(g)
        self.ops = {o["name"]: o for o in json.load(open(nlm.CATALOG, encoding="utf-8"))["operations"]}

    def run(self, d, *argv):
        return nlm.run_op(self.binary, str(d), [str(a) for a in argv], self.env)

    def staged(self, op, d):
        """사례를 d 에 차리고 명령을 돌려준다."""
        o, folder = self.ops[op], nlm.resolve_folder(self.ops[op].get("example_folder"))
        if folder and os.path.isdir(folder):
            why = nlm.stage(op, folder, str(d))
            assert not why, why
        if op in nlm.PREP:
            self.run(d, *nlm.PREP[op][0])
        if op == "modelmeta":   # 이 사례의 덱도 generate 로 먼저 만든다
            shutil.copy2(REPO / "examples/cclip/gen_board.yaml", d / "gen_board.yaml")
            self.run(d, "generate", "box", "gen_board.yaml")
        built = build_command(op, o["example"]["args"], d)
        assert not getattr(built, "error", None), built.error
        return built.argv

    def decks(self, op, d):
        """인자가 이름으로 가리키고 사례가 다시 쓰지 않는 덱 — (이름들, 그대로 돌린 rc, 글)."""
        names, todo = [], [self.ops[op]["example"]["args"]]
        while todo:
            v = todo.pop()
            todo += list(v.values()) if isinstance(v, dict) else v if isinstance(v, list) else []
            if isinstance(v, str) and v.lower().endswith(nlm.DECK_EXT) and not v.endswith(".dynain") and (d / v).is_file() and v not in names:
                names.append(v)
        before = {n: (d / n).stat().st_mtime_ns for n in names}
        rc, out = self.run(d, *self.argv)
        return [n for n in names if (d / n).is_file() and (d / n).stat().st_mtime_ns == before[n]], rc, out


def one_op(binary, op):
    """S — 덱마다 (이름, rc 그대로, rc, 그 카드를 말했나, 끝 글)."""
    r = Runner(binary)
    tmp = Path(tempfile.mkdtemp(prefix="unr_%s_" % op))
    try:
        d = tmp / "base"
        d.mkdir()
        r.argv = r.staged(op, d)
        decks, rc0, out0 = r.decks(op, d)
        rows = []
        for n in sorted(decks):
            v = tmp / ("v%d" % len(rows))
            v.mkdir()
            argv = r.staged(op, v)
            add(v / n, MOVED, [("moved.k", FAR)])
            rc, out = r.run(v, *argv)
            rows.append((n, rc, "INCLUDE_TRANSFORM" in out, out))
        return op, rc0, out0, rows, ""
    except Exception as e:  # noqa: BLE001 — 못 차린 op 은 FAIL 로 적는다
        return op, None, "", [], "%s: %s" % (type(e).__name__, e)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def quiet(out):
    return "따라가지 않는다" not in out and "찾지 못했다" not in out and "를 읽지 않는다" not in out


def section_sweep(binary):
    print("[S 카탈로그의 모든 op — *INCLUDE_TRANSFORM 을 말하거나 거절한다]")
    r = Runner(binary)
    names = [n for n, o in r.ops.items() if n not in NO_DECK]
    if not r.has_gmsh:
        skipped = [n for n in names if r.ops[n].get("requires_gmsh")]
        names = [n for n in names if n not in skipped]
        print("  gmsh 가 없어 보지 않는다 — " + ", ".join(skipped))
    check("S-0 NO_DECK 에 적은 op 이 카탈로그에 있다", NO_DECK <= set(r.ops), NO_DECK - set(r.ops))
    seen = 0
    with ThreadPoolExecutor(4) as ex:
        for op, rc0, out0, rows, err in ex.map(lambda n: one_op(binary, n), names):
            check("S %s — 사례가 돌고 읽는 덱이 있다" % op, not err and rc0 == 0 and rows, err or (rc0, out0[-200:]))
            check("S %s — 인클루드가 없으면 조용하다" % op, quiet(out0), out0)
            for deck, rc, said, out in rows:
                seen += 1
                check("S ★%s(%s) — 그 카드를 말한다(rc %s)" % (op, deck, rc), said or (rc != 0 and (op in PINNED or "*INCLUDE" in out)), (rc, out))
    print("  덱 %d" % seen)


def section_elsewhere(binary, tmp):
    print("[E 사례가 닿지 않는 길]")
    r = Runner(binary)

    def case(name, want, build):
        """build(폴더) 는 (명령, 그 카드를 넣을 덱) — 넣지 않으면 조용하고 넣으면 말한다."""
        for moved in (False, True):
            d = tmp / ("%s_%d" % (name, moved))
            d.mkdir(parents=True)
            argv, deck = build(d)
            if moved:
                add(d / deck, MOVED, [("moved.k", FAR)])
            rc, out = r.run(d, *argv)
            said = [l for l in out.splitlines() if "「" in l and "INCLUDE_TRANSFORM" in l and want in l]
            check("E ★%s — %s" % (name, "말한다" if moved else "카드가 없으면 조용하다"), rc == 0 and (len(said) == 1 if moved else quiet(out)), (rc, out))

    def copy(d, *paths):
        for p in paths:
            shutil.copy2(REPO / p, d / Path(p).name)

    def swap(d):
        copy(d, "examples/matswap/two_cubes.k", "examples/matswap/rubber.k")
        return ["matswap", "two_cubes.k", "rubber.k", "1", "out.k"], "rubber.k"

    def replace(deck):
        def build(d):
            copy(d, "examples/replace_test/base_model.k", "tests/test_shell_flat.k", "tests/test_shell_bent.k")
            (d / "a.yaml").write_text("base_model: base_model.k\noutput: out\noperations:\n  - type: replace\n    target_pid: 1\n"
                                      "    detail_flat: test_shell_flat.k\n    shell_bent: test_shell_bent.k\n    prestress: false\n")
            return ["assemble", "a.yaml"], deck
        return build

    def genvar(d):
        copy(d, "examples/arc30/arc30_flat.k")
        built = build_command("generate-var", r.ops["generate-var"]["example"]["args"], d)
        return built.argv + ["--ref", "arc30_flat.k"], "arc30_flat.k"

    def chain(d):
        copy(d, "examples/arc30/arc30_bent.k", "examples/arc30/arc30_flat.k")
        (d / "m.yaml").write_text("bent: arc30_bent.k\nflat: arc30_flat.k\noutput: out.k\nprestress:\n  enabled: true\n  output: pre\n  E: 210000\n  nu: 0.3\n")
        return ["map", "m.yaml"], "arc30_flat.k"

    case("matswap 위치 인자 — 번들", "번들", swap)
    case("assemble replace — 상세 메시", "replace", replace("test_shell_flat.k"))
    case("assemble replace — 기준 셸", "replace", replace("test_shell_bent.k"))
    case("generate-var --ref", "arc30_flat.k", genvar)
    case("map 의 고리 prestress — 한 번만", "arc30_flat.k", chain)


def section_plain(binary, tmp):
    print("[P 맨 *INCLUDE — 다루는 카드가 그 안에 있으면 말한다]")
    r = Runner(binary)
    mesh = [("map", "arc30_bent.k"), ("map", "arc30_flat.k"), ("shellmap", "arc_shell.k"), ("shellmap", "arc_flat.k"), ("unfold", "arc30_bent.k"),
            ("strain", "bent_shell.k"), ("strain", "formstrain_result.k"), ("prestress", "arc30_flat.k"), ("prestress", "arc30_mapped.k"),
            ("linkage-fit", "arm_flat.k"), ("linkage-fit", "arm_folded.k"), ("stackwrap", "ref_shell.k"), ("extract-surface", "bolt_simple_solid.k"),
            ("squeeze", "model.k"), ("neutralaxis", "flat_stack.k")]
    card = [("stabilize", "base_model.k", "*CONTROL_ENERGY"), ("optimize", "model.k", "*CONTROL_TIMESTEP"),
            ("implicit", "explicit.k", "*CONTROL_TIMESTEP"), ("modal", "explicit.k", "*CONTROL_BULK_VISCOSITY"),
            ("relax", "cylinder_wrapped.k", "*CONTROL_DYNAMIC_RELAXATION"), ("matswap", "rubber.k", "*MAT_ELASTIC")]
    figure = [("section", "flat_stack.k"), ("surfview", "flat_stack.k"), ("stackdiagram", "flat_stack.k")]

    def go(i, op, deck, body):
        d = tmp / ("p%d_%s" % (i, op))
        d.mkdir(parents=True)
        argv = r.staged(op, d)
        if body is not None:
            add(d / deck, ["*INCLUDE", "more.k"], [("more.k", body)] if body else [])
        rc, out = r.run(d, *argv)
        return rc, out, d

    jobs = [(op, deck, ["*NODE", "*ELEMENT_SOLID"], FAR) for op, deck in mesh] + \
           [(op, deck, [kw], [kw, i10(0, 0)] if kw != "*MAT_ELASTIC" else FAR) for op, deck, kw in card] + [(op, deck, [], FAR) for op, deck in figure]

    def job(a):
        k, (op, deck, kws, body) = a
        name = "%s(%s)" % (op, deck)
        rc, out, _ = go(3 * k, op, deck, body)
        say = [l for l in out.splitlines() if "[WARN]" in l and "more.k" in l and "를 읽지 않는다" in l]
        if kws:
            check("P ★%s — 끌어온 파일의 %s 를 말한다" % (name, " · ".join(kws)), rc == 0 and len(say) == 1 and all(w in say[0] for w in kws), (rc, out))
        else:
            check("P %s — 맨 *INCLUDE 는 읽으므로 조용하다" % name, rc == 0 and quiet(out), (rc, out))
        rc, out, _ = go(3 * k + 1, op, deck, OTHER)
        check("P %s — 다른 카드뿐인 인클루드에는 조용하다" % name, (rc == 0 and quiet(out)) or op == "matswap", (rc, out))   # 곡선도 번호를 가진 카드라 번들은 말한다
        rc, out, _ = go(3 * k + 2, op, deck, [])
        check("P ★%s — 못 찾은 파일을 말한다" % name, rc == 0 and any("「more.k」 를 찾지 못했다" in l and "[WARN]" in l for l in out.splitlines()), (rc, out))

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(job, enumerate(jobs)))
    # database 는 맨 *INCLUDE 를 읽어 그 안의 카드를 있는 카드로 센다(2026-12-26) — 못 찾은 파일만 말한다
    rc, out, d = go(900, "database", "test_model.k", ["*DATABASE_GLSTAT", i10(0, 0)])
    made = [f for f in d.glob("*.k") if f.name not in ("test_model.k", "more.k")]
    check("P database — 끌어온 파일의 카드는 다시 넣지 않고 조용하다", rc == 0 and quiet(out) and "[SKIP] *DATABASE_GLSTAT" in out and made and
          all("*DATABASE_GLSTAT" not in f.read_text() for f in made), (rc, out, made))
    rc, out, _ = go(901, "database", "test_model.k", [])
    check("P database — 못 찾은 파일을 말한다", rc == 0 and any("「more.k」 를 찾지 못했다" in l and "두 장이 된다" in l for l in out.splitlines()), (rc, out))
    csv = [(go(1000 + i, "strain", "bent_shell.k", b)[2] / "strain_output.csv").read_bytes() for i, b in enumerate((None, FAR))]
    check("P strain 의 산출은 바이트까지 그대로다", csv[0] == csv[1] and len(csv[0]) > 1000, [len(x) for x in csv])


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    tmp = Path(tempfile.mkdtemp(prefix="unread_"))
    try:
        section_sweep(binary)
        section_elsewhere(binary, tmp / "e")
        section_plain(binary, tmp / "p")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print()
    print("OK %d · FAIL %d" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("  - " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
