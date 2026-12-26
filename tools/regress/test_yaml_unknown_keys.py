#!/usr/bin/env python3
# 모르는 YAML 키를 op 마다 경고 한 줄 「모르는 키 X (비슷한 키: Y)」 로 알리고 rc 는 그대로인지 보는 회귀 시험
"""모르는 YAML 키 경고 (2026-12-03 · D12 사용자 결정 「경고 한 줄 — rc 는 그대로 두고 「모르는 키 X (비슷한 키: Y)」 를 찍는다」).

왜 이 시험이 있나.

  op 파서 마흔 남짓이 모르는 키를 말없이 건너뛰었다 — `frction: 0.2` 는 기본 마찰로, `outptu: a.k` 는 기본 산출 이름으로 돌았고 아무도
  몰랐다(contact · assemble 실측). 이제 공용 도우미(include/util/YamlUnknownKey.h)가 키마다 한 줄 경고를 내고 편집 거리가 가까운 아는
  키를 붙인다. 종료 코드는 그대로다. 이미 거절하는 op(id_floor · rebind_entities_after_remesh · cad_solid_merge_to_deck ·
  apply_carryover_plan)과 이미 경고하던 op(cnrb2spring · extract-parts · cleanup-nodes · foldsurface 꼴 아홉)은 그대로 둔다.

무엇을 보나.
  U-1 op 마다(도움말 사례) 대상 YAML 맨 앞에 첫 맨 위 키의 오타(끝 두 글자 바꿈)를 한 줄 더한다 → rc 가 원래 사례와 같다 ·
      「[op] 모르는 키 <오타> (비슷한 키: <키>)」 가 딱 한 줄
  U-2 하위 구역 · 목록 항목의 오타 — 자리를 대는 말(「— contacts[] 항목」 등)과 비슷한 키
  U-3 같은 모르는 키가 두 번 나와도 한 줄 · 아주 다른 키에는 「비슷한 키」 를 붙이지 않는다
  U-4 ★도움말 사례(모든 op)를 그대로 돌리면 「모르는 키」 줄이 하나도 없다(아는 키 표가 예제가 쓰는 키를 다 안다)
  U-5 거절하던 op 은 그대로 거절한다(id_floor — rc 1)
  U-6 ★오타가 멈춤의 까닭일 때도 경고가 오류보다 먼저 나온다(2026-12-04 · 리뷰 — 예전엔 읽기가 예외로 멈추면 모은 경고를 버렸다) —
      assemble `sorce:` · squeeze `prts:` · meshfix · tetremesh `modle:` → rc 1 · 「모르는 키 X (비슷한 키: Y)」 줄이 [ERROR] 줄보다 앞
  U-7 ★구조 op(convert · elform · disconnect)의 `config:` 감싸기(2026-12-04 사용자 결정 「바이너리가 감싸기를 안다」) — 플랫폼
      argbuild 는 이 셋의 설정을 맨 위 `config:` 아래로 감싸 쓴다. 감싼 설정은 「모르는 키」 0 줄 · 산출이 감싸지 않은 설정과 같다(예전엔
      플랫폼 잡마다 「모르는 키 config」 거짓 경고) · 감싼 안의 오타는 그대로 경고 · 값을 준 `config: x` 와 들여 쓴 `config:` 는 모르는 키
  U-8 ★목록 항목을 한 줄 꼴 `- {키: 값, …}` 로 적으면 읽는 op 말고는 모두 rc 1 · 산출 없음(2026-12-26 — formstrain · disconnect · matdb 는 첫 키를
      「{type」 으로 읽어 경고 한 줄 뒤 다른 덱을 rc 0 으로 냈다). 같은 설정의 줄 꼴은 rc 0

usage: test_yaml_unknown_keys.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "help"))
sys.dont_write_bytecode = True
from ops_help import OPS  # noqa: E402

FAILS, OKS = [], []
# 이 판이 경고를 넣은 op(도움말 사례에 대상 YAML 이 있는 것) — 이미 경고 · 거절하던 op 은 뺀다
COVERED = ("generate", "generate-var", "battery", "cclip", "convert", "refine", "elform", "disconnect", "offset", "wrap", "restack",
           "update", "iga", "tetremesh", "meshfix", "cnrb2solid", "merge", "strip", "squeeze", "formstrain", "warpage", "bend",
           "indent", "matdb", "matswap", "assemble", "load", "boundary", "rbe", "contact", "relax", "stabilize", "database",
           "hfdamp", "implicit", "explicit", "modal", "ale", "optimize", "modelmeta")
KEYLINE = re.compile(r"^([A-Za-z_][\w.\-]*)\s*:")
ENV = dict(os.environ)
if not ENV.get("KOOREMAPPER_GMSH") and os.path.exists(os.path.join(REPO, "dist", "gmsh", "gmsh")):
    ENV["KOOREMAPPER_GMSH"] = os.path.join(REPO, "dist", "gmsh", "gmsh")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def target_of(spec):
    """제 명령이 읽는 YAML — files 에 있으면 그 이름, needs 에만 있으면 그 경로."""
    last = spec["cmds"][-1].split()
    t = [a for a in last if a.endswith((".yaml", ".yml"))]
    return t[-1] if t else None


def run_case(binary, spec, mutate=None):
    """사례를 새 폴더에서 돈다 → (rc, 마지막 명령의 화면). mutate(text) 가 대상 YAML 을 바꾼다."""
    tmp = tempfile.mkdtemp(prefix="yuk_")
    try:
        for need in spec["needs"]:
            dst = os.path.join(tmp, need)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(os.path.join(REPO, need), dst)
        for name, content in spec["files"].items():
            p = os.path.join(tmp, name)
            os.makedirs(os.path.dirname(p) or tmp, exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
        t = target_of(spec)
        if mutate and t:
            p = os.path.join(tmp, t)
            with open(p, encoding="utf-8") as f:
                text = f.read()
            with open(p, "w", encoding="utf-8") as f:
                f.write(mutate(text))
        rc, out = 0, ""
        for c in spec["cmds"]:
            r = subprocess.run([binary] + c.split()[1:], cwd=tmp, capture_output=True, text=True, timeout=900, env=ENV,
                               encoding="utf-8", errors="replace")
            rc, out = r.returncode, r.stdout + r.stderr
            if rc != 0:
                break
        return rc, out
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def typo(k):
    """끝 두 글자를 바꾼 오타(같은 글자면 끝에 x) — 편집 거리 1."""
    if len(k) >= 2 and k[-1] != k[-2]:
        return k[:-2] + k[-1] + k[-2]
    return k + "x"


def unknown_lines(out):
    return [l.strip() for l in out.splitlines() if "모르는 키" in l]


def run_yaml(binary, d, op, text, name="c.yaml"):
    with open(os.path.join(d, name), "w", encoding="utf-8") as f:
        f.write(text)
    args = {"generate": [binary, op, "box", name],
            "squeeze": [binary, op, "box.k", name, "osq"]}.get(op, [binary, op, name])   # squeeze <메시> <설정> <접두>
    r = subprocess.run(args, cwd=d, capture_output=True, text=True, timeout=900, env=ENV, encoding="utf-8", errors="replace")
    return r.returncode, r.stdout + r.stderr


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    specs = {s["name"]: s for s in OPS}

    print("[U-4 도움말 사례를 그대로 — 「모르는 키」 줄이 없다]")
    base = {}
    for spec in OPS:
        if not spec["cmds"]:
            continue
        rc, out = run_case(binary, spec)
        base[spec["name"]] = rc
        lines = unknown_lines(out)
        check("U-4 %s — 도움말 사례에 「모르는 키」 줄 없음" % spec["name"], not lines, lines[:3])

    print("[U-1 op 마다 맨 위 키 오타 — 경고 한 줄 · rc 그대로]")
    for name in COVERED:
        spec = specs[name]
        t = target_of(spec)
        src = spec["files"].get(t) if t in spec["files"] else open(os.path.join(REPO, t), encoding="utf-8").read()
        first = next((m.group(1) for m in (KEYLINE.match(l) for l in src.splitlines()) if m), None)
        if not first:
            check("U-1 %s — 대상 YAML 에서 맨 위 키를 찾는다" % name, False, t)
            continue
        bad = typo(first)
        rc, out = run_case(binary, spec, mutate=lambda text, b=bad: "%s: 1   # 오타 시험\n%s" % (b, text))
        want = "[%s] 모르는 키 %s (비슷한 키: %s)" % (name, bad, first)
        lines = unknown_lines(out)
        check("U-1 %s — 「%s」 한 줄 · rc %d 그대로" % (name, want, base.get(name, -1)),
              rc == base.get(name) and len(lines) == 1 and want in lines[0], (rc, base.get(name), lines[:3]))

    print("[U-2 하위 구역 · 목록 항목의 오타 — 자리와 비슷한 키]")
    root = tempfile.mkdtemp(prefix="yuk2_")
    try:
        box = os.path.join(root, "box.k")
        with open(os.path.join(root, "b.yaml"), "w") as f:
            f.write("output: box.k\nlx: 2.0\nly: 2.0\nlz: 2.0\nnx: 2\nny: 2\nnz: 2\n")
        subprocess.run([binary, "generate", "box", "b.yaml"], cwd=root, capture_output=True, text=True, timeout=300)
        cases = [
            ("contact", "model: box.k\noutput: o.k\ncontacts:\n  - action: create\n    type: automatic_single_surface\n"
                        "    slave: { pid: 1 }\n    frction: 0.2\n", "frction", "friction", "contacts[] 항목"),
            ("assemble", "base_model: box.k\noutput: oa\noperations:\n  - type: squeeze\n    target_pid: 1\n"
                         "    eps_zz: -0.01\nmaterial:\n  E: 210000.0\n  nu: 0.3\n", "eps_zz", "eps_z", "operations[] 항목"),
            ("assemble", "base_model: box.k\noutput: ob\noperations:\n  - type: squeeze\n    target_pid: 1\n    eps_z: -0.01\n"
                         "material:\n  E: 210000.0\n  nuu: 0.3\n", "nuu", "nu", "material 아래"),
            ("load", "model: box.k\noutput: ol.k\nloads:\n  - part: 1\n    mode: pressure\n    valeu: 1.0\n",
             "valeu", "value", "loads[] 항목"),
            ("boundary", "model: box.k\noutput: ob.k\nboundaries:\n  - part: 1\n    dof: all\n    selcet: all\n",
             "selcet", "select", "boundaries[] 항목"),
            ("merge", "model: box.k\noutput: om.k\nmerge:\n  - pids: [1]\n    nmae: x\n", "nmae", "name", "merge[] 항목"),
            ("tetremesh", "model: box.k\noutput: ot.k\nquality:\n  min_jacobain: 0.2\n", "min_jacobain", "min_jacobian",
             "quality 아래"),
            ("matdb", "model: box.k\noutput: od\nmaterials:\n  - match: '*'\n    mat_tpye: steel\n", "mat_tpye", "mat_type",
             "materials[] 항목"),
            ("database", "model: box.k\noutput: odb.k\nascii:\n  glstta: true\n", "glstta", "glstat", "ascii 아래"),
        ]
        for op, text, bad, near, where in cases:
            d = os.path.join(root, "%s_%s" % (op, bad))
            os.makedirs(d)
            shutil.copy(box, d)
            rc, out = run_yaml(binary, d, op, text)
            lines = unknown_lines(out)
            want = "[%s] 모르는 키 %s (비슷한 키: %s) — %s" % (op, bad, near, where)
            check("U-2 %s — 「%s」" % (op, want), len(lines) == 1 and want in lines[0], (rc, lines[:3], out[-200:]))
        # battery 구역 · squeeze 목록 항목(설정만 읽어도 말한다)
        d = os.path.join(root, "bat")
        os.makedirs(d)
        rc, out = run_yaml(binary, d, "battery", "output: bt\nmodel_type: stacked\ntier: -1\nmode: dent\n"
                                                    "geometry:\n  cell_widht: 30\n")
        lines = unknown_lines(out)
        check("U-2 battery — 「모르는 키 cell_widht (비슷한 키: cell_width) — geometry 아래」",
              rc == 0 and len(lines) == 1 and "[battery] 모르는 키 cell_widht (비슷한 키: cell_width) — geometry 아래" in lines[0],
              (rc, lines))
        d = os.path.join(root, "sq")
        os.makedirs(d)
        shutil.copy(box, d)
        rc, out = run_yaml(binary, d, "squeeze", "parts:\n  - pid: 1\n    esp_z: -0.01\nmaterial:\n  E: 210000.0\n  nu: 0.3\n")
        lines = unknown_lines(out)
        check("U-2 squeeze — 「모르는 키 esp_z (비슷한 키: eps_z) — parts[] 항목」",
              len(lines) == 1 and "[squeeze] 모르는 키 esp_z (비슷한 키: eps_z) — parts[] 항목" in lines[0], (rc, lines))

        print("[U-3 같은 키 두 번은 한 줄 · 먼 키는 비슷한 키 없음]")
        d = os.path.join(root, "dup")
        os.makedirs(d)
        shutil.copy(box, d)
        rc, out = run_yaml(binary, d, "contact", "model: box.k\noutput: o.k\ncontacts:\n  - action: create\n"
                           "    type: automatic_single_surface\n    slave: { pid: 1 }\n    frction: 0.2\n"
                           "  - action: create\n    type: automatic_single_surface\n    slave: { pid: 1 }\n    frction: 0.3\n"
                           "    zzz_note: x\n")
        lines = unknown_lines(out)
        check("U-3 같은 오타 frction 이 두 항목에 — 한 줄", sum("frction" in l for l in lines) == 1, lines)
        check("U-3 아주 다른 키 zzz_note — 「비슷한 키」 없이 한 줄",
              any("모르는 키 zzz_note — contacts[] 항목" in l and "비슷한 키" not in l for l in lines), lines)
        rc2, out2 = run_yaml(binary, d, "contact", "model: box.k\noutput: o2.k\ncontacts:\n  - action: create\n"
                             "    type: automatic_single_surface\n    slave: { pid: 1 }\n    friction: 0.2\n")
        check("U-3 rc 는 경고와 무관하다(오타 없는 쌍둥이와 같다)", rc == rc2, (rc, rc2))

        print("[U-6 멈춤의 까닭인 오타 — 경고가 오류보다 먼저]")
        d = os.path.join(root, "lost")
        os.makedirs(d)
        shutil.copy(box, d)
        shutil.copy(os.path.join(REPO, "examples", "mesh", "tetramesh.k"), d)
        for op, text, bad, good in (
                ("assemble", "base_model: box.k\noutput: o\noperations:\n  - type: bend\n    target_pid: 1\n    plane: xy\n"
                             "    mode: deform\n    sorce: formula\n    expression: \"0.1*x1\"\n", "sorce", "source"),
                ("squeeze", "prts:\n  - pid: 1\n    eps_x: -0.01\nmaterial:\n  E: 210000.0\n  nu: 0.3\n", "prts", "parts"),
                ("meshfix", "modle: tetramesh.k\noutput: mf.k\npid: 1\n", "modle", "model"),
                ("tetremesh", "modle: tetramesh.k\noutput: tr.k\nbackend: localimprove\n", "modle", "model")):
            rc, out = run_yaml(binary, d, op, text)
            ls = out.splitlines()
            wi = [i for i, l in enumerate(ls) if ("모르는 키 " + bad) in l and ("비슷한 키: " + good) in l]
            ei = [i for i, l in enumerate(ls) if "[ERROR]" in l]
            check("★U-6 %s 「%s」 로 멈춤 — rc 1 · 「모르는 키 %s (비슷한 키: %s)」 가 [ERROR] 보다 앞" % (op, bad, bad, good),
                  rc == 1 and wi and ei and wi[0] < ei[0], (rc, [l for l in ls if "WARN" in l or "ERROR" in l][:4]))

        print("[U-7 구조 op 의 config: 감싸기 — 아는 줄 · 안의 키는 잰다]")
        wrap_cases = {   # op: (덱, 감싸지 않은 설정 줄들, 오타 줄, 오타 · 비슷한 키) — 줄은 argbuild 가 쓰는 차례 그대로
            "convert": (os.path.join(REPO, "examples", "tet10", "two_tets.k"),
                        ["type: tet10", "base_model: two_tets.k", "output: o", "elform: 17"], "elfrom: 17", ("elfrom", "elform")),
            "elform": (os.path.join(REPO, "examples", "elform", "simple_hex.k"),
                       ["base_model: simple_hex.k", "output: o", "operations:", "  - type: elform", "    target_elform: 2"],
                       "    traget_elform: 2", ("traget_elform", "target_elform")),
            "disconnect": (os.path.join(REPO, "examples", "disconnect", "two_hex_2part.k"),
                           ["base_model: two_hex_2part.k", "output: o", "operations:", "  - type: disconnect", "    mode: czm",
                            "    target_pid: 0", "    cohesive_part_id: 99", "    failure_strain: 0.5"],
                           "    failure_stain: 0.5", ("failure_stain", "failure_strain")),
        }

        def deck_body(path):
            return [l for l in open(path, encoding="utf-8", errors="replace").read().splitlines() if not l.startswith("$")]

        for op, (deck, body, bad_line, (bad, good)) in wrap_cases.items():
            outs = {}
            for tag, text in (("flat", "\n".join(body) + "\n"),
                              ("wrap", "config:\n" + "".join("  " + l + "\n" for l in body))):
                d = os.path.join(root, "w_%s_%s" % (op, tag))
                os.makedirs(d)
                shutil.copy(deck, d)
                rc, out = run_yaml(binary, d, op, text)
                outs[tag] = (rc, unknown_lines(out), deck_body(os.path.join(d, "o.k")) if os.path.exists(os.path.join(d, "o.k")) else None, out)
            rc, lines, deck_out, out = outs["wrap"]
            check("★U-7 %s 감싼 설정 — 「모르는 키」 0 줄 · rc 0 · 산출이 감싸지 않은 설정과 같다" % op,
                  rc == 0 and not lines and deck_out is not None and deck_out == outs["flat"][2] and outs["flat"][0] == 0,
                  (rc, lines, out[-300:]))
            d = os.path.join(root, "w_%s_typo" % op)
            os.makedirs(d)
            shutil.copy(deck, d)
            typo_body = [bad_line if l.strip().split(":")[0] == good else l for l in body]
            rc, out = run_yaml(binary, d, op, "config:\n" + "".join("  " + l + "\n" for l in typo_body))
            lines = unknown_lines(out)
            check("U-7 %s 감싼 안의 오타 — 「모르는 키 %s (비슷한 키: %s)」 한 줄" % (op, bad, good),
                  len(lines) == 1 and ("모르는 키 %s (비슷한 키: %s)" % (bad, good)) in lines[0], (rc, lines))
        d = os.path.join(root, "w_convert_notwrap")
        os.makedirs(d)
        shutil.copy(wrap_cases["convert"][0], d)
        rc, out = run_yaml(binary, d, "convert", "config: x\ntype: tet10\nbase_model: two_tets.k\noutput: o\n")
        check("U-7 convert 값을 준 `config: x` — 감싸기가 아니다 · 「모르는 키 config」", unknown_lines(out) == ["[WARN] [convert] 모르는 키 config"],
              unknown_lines(out))
        rc, out = run_yaml(binary, d, "convert", "type: tet10\nbase_model: two_tets.k\noutput: o\nnote:\n  config:\n")
        check("U-7 convert 들여 쓴 `config:` — 맨 위가 아니다 · 「모르는 키 config」",
              "[WARN] [convert] 모르는 키 config" in unknown_lines(out), unknown_lines(out))

        print("[U-8 목록 항목의 한 줄 꼴]")
        flow_cases = {
            "disconnect": (wrap_cases["disconnect"][0], wrap_cases["disconnect"][1]),
            "matdb": (wrap_cases["disconnect"][0], ["model: two_hex_2part.k", "output: o", "materials:", "  - mid: 1", "    mat_type: MAT_ELASTIC", "    match: steel"]),
        }
        for op, (deck, body) in flow_cases.items():
            at = next(i for i, l in enumerate(body) if l.startswith("  - "))
            one = body[:at] + ["  - {" + ", ".join(l.strip().lstrip("- ") for l in body[at:]) + "}"]
            got = {}
            for tag, lines in (("줄", body), ("한 줄", one)):
                d = os.path.join(root, "f_%s_%s" % (op, len(got)))
                os.makedirs(d)
                shutil.copy(deck, d)
                rc, out = run_yaml(binary, d, op, "\n".join(lines) + "\n")
                got[tag] = (rc, os.path.exists(os.path.join(d, "o.k")), out)
            check("U-8 %s 줄 꼴 — rc 0 · 산출이 있다(대조)" % op, got["줄"][:2] == (0, True), got["줄"][2][-300:])
            check("★U-8 %s 한 줄 꼴 — rc 1 · 산출 없음 · 적는 법을 말한다" % op,
                  got["한 줄"][:2] == (1, False) and "한 줄 꼴" in got["한 줄"][2] and "키마다 한 줄로" in got["한 줄"][2], got["한 줄"][2][-300:])

        print("[U-5 거절하던 op 은 그대로]")
        d = os.path.join(root, "idf")
        os.makedirs(d)
        shutil.copy(box, d)
        rc, out = run_yaml(binary, d, "id_floor", "model: box.k\noutput: f.json\nzz_unknown: 1\n")
        check("U-5 id_floor 모르는 키 — rc 1 거절 그대로", rc == 1 and "모르는 키: zz_unknown" in out, (rc, out[-200:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print()
    if FAILS:
        print("FAIL — %d 항 실패 / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
