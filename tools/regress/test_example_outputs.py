#!/usr/bin/env python3
# 저장소 예제에 든 산출 파일이 지금 바이너리의 산출과 같은지 보는 회귀 시험
"""예제의 산출이 낡지 않았나 (2026-12-26).

왜 이 시험이 있나.

  examples 의 arc30 · shellmap_arc · shellmap_spline · replace_test · squeeze_interference · wrap 에는 명령의 산출도 함께 들어 있다. 그 파일들이 2026-02 ~ 09 의
  바이너리가 낸 것이라 *INITIAL_STRESS_SOLID 의 칸 폭이 옛 꼴이었고, arc30_mapped.k 는 요소 600 개의 부피가 모두 음수였다(지금 map 은 양수로 낸다).
  예제를 열어 본 사람은 지금 명령이 그런 덱을 낸다고 읽는다.
  `offset` 의 산출(examples/offset · tests/offset)도 같다(2026-12-27) — +z 로 돌출한 층에 부피가 0 인 요소가 180 개 있었고, 열넷은 `*END` 가
  재질 카드의 끝에 붙어 있었다.

무엇을 보나.
  A. 아래 표의 명령을 임시 폴더의 사본에서 다시 돌리면 저장소의 파일과 같다 — `$` 줄(쓴 시각 · 입력 이름)은 빼고, 수는 같은 키워드 안 가장 큰 값의 1e-6 까지 같게 본다
     (컴파일러가 다르면 끝자리가 다를 수 있다)
  B. 그 산출 메시에 부피가 음수인 요소가 없다
  C. tests/offset/baseline 의 수가 지금 산출과 같다(2026-12-28 — 그 수를 읽는 run_regression.ps1 은 PowerShell 이 있어야 돌아, 바닥까지 돌출하던 때의 580 이 남아 있었다)

산출이 뜻대로 바뀌었으면 `test_example_outputs.py <바이너리> --write` 가 다른 파일만 새 산출로 바꾼다.

usage: test_example_outputs.py <KooRemapper 바이너리> [--write]
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FAILS = []
A, S, P = "examples/arc30/", "examples/shellmap_arc/arc_", "examples/shellmap_spline/spline_"
MAT = "--E 210000 --nu 0.3"
# (도는 폴더, 인자, 그 폴더에서 본 산출) — 뒤 명령이 앞 명령의 산출을 읽는다
RUNS = [(".", "map %sarc30_bent.k %sarc30_%s.k %sarc30_%s.k" % (A, A, src, A, dst), [A + "arc30_%s.k" % dst])
        for src, dst in (("flat", "mapped"), ("flat", "mapped_from_original"), ("flat_fine", "mapped_fine"))]
for un, re_ in (("unfolded", "remapped"), ("test_unfolded", "test_remapped")):
    RUNS += [(".", "unfold %sarc30_bent.k %sarc30_%s.k" % (A, A, un), [A + "arc30_%s.k" % un]),
             (".", "map %sarc30_bent.k %sarc30_%s.k %sarc30_%s.k" % (A, A, un, A, re_), [A + "arc30_%s.k" % re_])]
for strain, out in (("engineering", "prestress"), ("green", "green")):
    RUNS.append((".", "prestress %s --strain %s %sarc30_flat.k %sarc30_mapped.k %sarc30_test_%s.dynain" % (MAT, strain, A, A, A, out),
                 [A + "arc30_test_%s.%s" % (out, e) for e in ("k", "dynain")]))
for d in (S, P):
    RUNS += [(".", "shellmap %sshell.k %sflat.k %smapped.k" % (d, d, d), [d + "mapped.k"]),
             (".", "prestress %s --strain engineering --csv %sflat.k %smapped.k %sprestress.dynain" % (MAT, d, d, d), [d + "prestress." + e for e in ("k", "dynain", "csv")]),
             (".", "prestress %s --strain green %sflat.k %smapped.k %sprestress_green.dynain" % (MAT, d, d, d), [d + "prestress_green." + e for e in ("k", "dynain")])]
RUNS += [("examples/replace_test", "assemble %s.yaml" % y, outs) for y, outs in (
    ("assemble_combined", ["assembled_combined_result.k", "assembled_combined_result.dynain"]),
    ("assemble_dr_term_test", ["assembled_dr_term_result.k", "assembled_dr_term_result.dynain"]),
    ("assemble_dr_test", ["assembled_dr_result.k", "assembled_dr_result.dynain"]),
    ("assemble_replace_squeeze", ["assembled_replace_squeeze_result.k", "assembled_replace_squeeze_result.dynain"]),
    ("assemble_replace", ["assembled_replace_result.k", "assembled_replace_result.dynain"]),
    ("assemble_restack_mismatch", ["restack_mismatch_result.k"]), ("assemble_restack_test", ["restack_result.k"]),
    ("assemble_tshell_test", ["tshell_result.k", "tshell_result.dynain"]))]
RUNS += [("examples/squeeze_interference", "assemble assemble_test.yaml", ["assembled_result.k", "assembled_result.dynain"]),
         ("examples/squeeze_interference", "squeeze interference_model.k squeeze_config.yaml interference_squeezed", ["interference_squeezed.k", "interference_squeezed.dynain"]),
         ("examples/wrap", "wrap wrap_test.yaml", ["cylinder_wrapped.k", "cylinder_wrapped.dynain"])]
OFF = [("examples/offset", y, o) for y, o in (
    ("01_basic_solid_tied", "01_basic_result"), ("02_solid_multi_layer", "02_multi_layer_result"), ("03_tshell_offset", "03_tshell_result"), ("04_shell_offset", "04_shell_result"),
    ("05_normal_direction", "05_normal_result"), ("06_czm_connection", "06_czm_result"), ("07_contact_mode", "07_contact_result"), ("08_local_normals", "08_local_normals_result"),
    ("09_region_selection", "09_region_result"), ("10_variable_thickness", "10_variable_thickness_result"), ("11_combined_advanced", "11_combined_result"),
    ("12_dual_prestress", "12_dual_prestress_result"), ("solid_tied", "solid_tied_result"))]
OFF += [("tests/offset", y, o) for y, o in (
    ("COMPREHENSIVE_TEST", "comprehensive_test_result"), ("local_normal_test", "local_normal_result"), ("region_bbox_test", "region_bbox_result"),
    ("region_node_range_test", "region_node_range_result"), ("test_multi_material", "test_multi_material_result"), ("test_negative_normal", "test_negative_normal_result"),
    ("test_negative_z", "test_negative_z_result"), ("test_tet4_offset", "test_tet4_offset_result"), ("variable_thickness_test", "variable_thickness_result"))]
OFF += [("tests/offset/regression", y, y) for y in ("01_solid_tied", "02_tshell_multi", "03_shell_offset", "04_czm_mode", "05_contact_mode", "06_dual_prestress", "07_normal_direction", "08_multi_layer_solid")]
OFF += [("tests", "offset%s_test" % k, "offset%s_result" % (k or "_test")) for k in ("", "_shell", "_tshell")]
RUNS += [(w, "assemble %s.yaml" % y, [o + ".k"]) for w, y, o in OFF]
NUM = re.compile(r"[-+]?\d+\.?\d*(?:[eE][-+]?\d+)?")


def check(name, ok, detail=""):
    print("  %-96s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[:400]))
    return ok


def card_lines(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return [ln.rstrip() for ln in f.read().split("\n") if ln[:1] != "$" and ln.strip()]


def difference(old, new):
    """카드 줄이 갈리는 첫 자리 — 같으면 빈 글."""
    a, b = card_lines(old), card_lines(new)
    if len(a) != len(b):
        return "카드 줄 %d → %d" % (len(a), len(b))
    start = 0
    for i in range(len(a) + 1):
        if i < len(a) and a[i][:1] != "*":
            continue
        rows = [(x, y) for x, y in zip(a[start:i], b[start:i]) if x != y]   # 한 키워드의 줄
        big = max([abs(float(v)) for x, _ in rows for v in NUM.findall(x)] or [0.0])
        for x, y in rows:
            u, v = NUM.findall(x), NUM.findall(y)
            if x[:1] == "*" or NUM.sub("#", x) != NUM.sub("#", y) or any(abs(float(p) - float(q)) > 1e-6 * big for p, q in zip(u, v)):
                return "「%s」 → 「%s」" % (x[:90], y[:90])
        start = i
    return ""


def metrics(log, deck):
    """tests/offset/run_regression.ps1 이 견주는 수 — 같은 글에서 같은 차례로 뽑는다."""
    out, text = {}, open(deck, encoding="utf-8", errors="replace").read()
    for key, pat in (("solid_elements", r"Created (\d+) solid elements"), ("shell_elements", r"Created \d+ nodes, (\d+) shell elements"), ("czm_elements", r"Created (\d+) CZM elements"),
                     ("nodes_added", r"Added: (\d+) nodes"), ("elements_added", r"Added: \d+ nodes, (\d+) elements"), ("num_layers", r"(\d+) layers")):
        m = re.search(pat, log, re.I)
        if m:
            out[key] = int(m.group(1))
    dynain = deck[:-2] + ".dynain"
    out["has_dynain"] = os.path.exists(dynain)
    if out["has_dynain"] and "*INITIAL_STRESS_SOLID" in open(dynain, encoding="utf-8", errors="replace").read():
        out["has_initial_stress"] = True
    for kind in ("solid", "shell", "tshell"):
        n = len(re.findall(r"\*ELEMENT_%s\b" % kind.upper(), text))
        if n:
            out["k_%s_sections" % kind] = n
    if "*MAT_COHESIVE_MIXED_MODE" in text.upper():
        out["has_czm_material"] = True
    if re.search(r"\$.*CONTACT.*template", text, re.I):
        out["has_contact_template"] = True
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary, write = os.path.abspath(sys.argv[1]), "--write" in sys.argv[2:]
    root = tempfile.mkdtemp(prefix="example_out_")
    try:
        for d in sorted({os.path.dirname(o) if w == "." else w for w, _a, outs in RUNS for o in outs} - {"tests", "tests/offset/regression"} | {"examples/tet10"}):
            shutil.copytree(os.path.join(REPO, d), os.path.join(root, d))
        for f in ["test_shell_bent.k", "test_shell_flat.k"] + [n for w, a, outs in RUNS if w == "tests" for n in [a.split()[1]] + outs]:   # 앞의 둘은 replace_test 의 설정이 가리키는 입력
            shutil.copyfile(os.path.join(REPO, "tests", f), os.path.join(root, "tests", f))
        for where, args, outs in RUNS:
            for o in outs:
                os.remove(os.path.join(root, where, o))
            p = subprocess.run([binary] + args.split(), cwd=os.path.join(root, where), capture_output=True, text=True, errors="replace", timeout=600)
            print("[%s$ %s]" % ("" if where == "." else where + " ", args))
            for o in outs:
                rel = os.path.normpath(os.path.join(where, o))
                new, old = os.path.join(root, rel), os.path.join(REPO, rel)
                if not check("%s — rc 0 · 산출이 있다" % rel, p.returncode == 0 and os.path.exists(new), (p.stdout + p.stderr)[-300:]):
                    continue
                why = difference(old, new)
                if why and write:
                    shutil.copyfile(new, old)
                    print("  바꿨다 — %s   %s" % (rel, why))
                    why = ""
                check("A  %s — 저장소의 파일이 지금 산출과 같다" % rel, not why, why)
                # 응집 층(czm)은 두께가 0 이라 뺀다
                if o.endswith(".k") and (args.split()[0] in ("map", "unfold", "shellmap", "prestress") or ("offset" in where + o and "czm" not in o)):
                    q = subprocess.run([binary, "info", old], capture_output=True, text=True, errors="replace", timeout=600)
                    neg = [ln.strip() for ln in q.stdout.splitlines() if "Negative Jacobian" in ln]
                    check("B  %s — 부피가 음수인 요소가 없다" % rel, q.returncode == 0 and "positive Jacobian" in q.stdout and not neg, neg)
                if where == "tests/offset/regression":
                    rel = "tests/offset/baseline/%s_metrics.json" % o[:-2]
                    now = metrics(p.stdout, new)
                    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
                        kept = json.load(f)
                    if write and kept != now:
                        with open(os.path.join(REPO, rel), "w", encoding="utf-8") as f:
                            f.write("{\n" + ",\n".join('    "%s":  %s' % (k, json.dumps(v)) for k, v in now.items()) + "\n}\n")
                        print("  바꿨다 — %s" % rel)
                        kept = now
                    check("C  %s — 적힌 수가 지금 산출과 같다" % rel, kept == now, {k: (kept.get(k), now.get(k)) for k in set(kept) | set(now) if kept.get(k) != now.get(k)})
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("--- 실패 %d건 ---" % len(FAILS))
        for f in FAILS:
            print("  " + f)
        return 1
    print("ALL PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
