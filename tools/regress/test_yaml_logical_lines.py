#!/usr/bin/env python3
# YAML 논리 줄 앞단 회귀 시험 — PyYAML 기본 폭 80 으로 접힌 값 · 블록 스칼라 안 줄 · 이을 수 없는 꼴이 op 마다 같은 값으로 읽히는가
"""YAML 논리 줄 앞단(include/util/YamlLogicalLines.h · 2026-12-04).

왜 이 시험이 있나.

  op 파서 마흔여 개는 줄마다 'key: value' 를 읽는다. PyYAML(플랫폼 argbuild · pyKooCAE — 기본 폭 80)은 긴 값을 접어 쓴다 —
  흐름 목록 'keywords: [..., \\n  ...]' · 접힌 평문 'expression: … +\\n  0.05 * x1/L1' · 끝 '\\' 로 잇는 큰따옴표
  "\\uC544…\\\\\\n  \\uB2E4…" · 작은따옴표 제목 'Adhesive … by the\\n  QA team, status: approved'. 예전엔 첫 줄만 값으로 읽어
  둘째 줄 칸을 버리거나(strip 이 *MAT_ELASTIC 을 남겼다 · bend 수식이 반만 남았다 · relax 산출 이름이 '"\\uC544…\\' 였다)
  이어진 줄을 키로 읽었다(「모르는 키 QA team, status」). 블록 스칼라('notes: |')의 내용 줄도 카드 키가 아닌 op 은 진짜 키로 읽어
  'notes: |' 안의 'output: old_box.k' 가 산출 이름을 바꿨다(generate · refshell 은 그 이름으로 썼다).
  사용자 결정(2026-12-04) 「쓰는 쪽은 안 접고 읽는 쪽은 이어 읽는다」 — 파서가 읽기 전에 한 번 논리 줄을 만든다. 이을 수 없는 꼴은 rc 1.

무엇을 보나 — 덱은 generate box(help 사례 box.yaml) · examples/merge/three_layer.k.
  L-1 흐름 목록 — strip keywords 를 PyYAML 기본 폭으로 쓰면 둘째 줄로 접힌다: 셋 다 뗀다 · elform target_pids '[2,\\n  3]'(단독 · assemble)
  L-2 접힌 평문 — bend 수식을 폭 80 으로 쓴 YAML 과 한 줄 YAML 의 산출 덱이 같다(단독 · assemble)
  L-3 접힌 큰따옴표 '\\' — relax output 을 PyYAML(allow_unicode=False)이 쓴 긴 한글 이름: 그 이름의 파일이 생긴다
  L-4 접힌 작은따옴표 — offset part_title 이 둘째 줄로 접혀도 모르는 키 경고가 없고 *PART 제목이 통째다(단독 · assemble)
  L-5 블록 스칼라 — 'notes: |' 안의 'model: · output: · lz:' 줄을 키로 읽지 않는다(op 여럿 · 경고는 notes 한 줄)
  L-6 이을 수 없는 꼴 — 'notes: v2\\n  E: 5.0'(squeeze) · 닫히지 않은 따옴표 · '[' 는 rc 1 · 「YAML N번째 줄」 · 쓰지 않는다
  L-7 squeeze — material 구역 뒤 맨 위 'E: 1.0' 은 모르는 키로 알린 대로 쓰지 않는다(예전엔 알리고도 E 를 1.0 으로 썼다 · 리뷰 15)

usage: test_yaml_logical_lines.py <KooRemapper 바이너리>
"""
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KR, "tools", "help"))
from ops_help import OPS  # noqa: E402

try:
    import yaml
except ImportError:
    yaml = None

FAILS = []
SPECS = {o["name"]: o for o in OPS}
BOX_YAML = SPECS["relax"]["files"]["box.yaml"]


def check(name, cond, detail=""):
    print("  %-74s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:400]) if detail else ""))


def run(binary, cwd, args):
    p = subprocess.run([binary] + args, cwd=cwd, capture_output=True, text=True, timeout=600,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def box_dir(binary, root, name):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "box.yaml"), "w", newline="\n") as f:
        f.write(BOX_YAML)
    rc, out = run(binary, d, ["generate", "box", "box.yaml"])
    assert rc == 0, out[-300:]
    return d


def write(d, name, text):
    with open(os.path.join(d, name), "w", newline="\n", encoding="utf-8") as f:
        f.write(text)


def dump80(cfg, flow=False):
    """PyYAML 기본 폭(80)으로 — 플랫폼 argbuild(default_flow_style=False) · pyKooCAE 가 쓰는 꼴. allow_unicode=False(pyKooCAE 쓰기와
    같다). flow=True 면 수 · 글자만 든 목록을 흐름 꼴 [a, b] 로(default_flow_style=None — PyYAML 기본)."""
    return yaml.safe_dump(cfg, allow_unicode=False, sort_keys=False, default_flow_style=None if flow else False)


def dump_wide(cfg, flow=False):
    return yaml.safe_dump(cfg, allow_unicode=False, sort_keys=False, default_flow_style=None if flow else False, width=4096)


def errs(out):
    return [l for l in out.splitlines() if "ERROR" in l or "WARN" in l]


def deck_hash(p):
    """산출 글 전체의 지문 — 쓴 시각 줄(「$ Date: … 초까지」)은 뺀다(2026-12-26 — 예전엔 `*NODE` 부터만 보아 dynain 은 마지막 글자 하나만 견줬다)."""
    if not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="replace").read()
    return hashlib.md5("\n".join(l for l in t.split("\n") if not l.startswith("$ Date: ")).encode()).hexdigest()[:10]


def elforms(p):
    """*PART PID → *SECTION_SOLID ELFORM."""
    if not os.path.exists(p):
        return None
    t = open(p, encoding="utf-8", errors="replace").read().split("\n")
    secs, parts = {}, {}
    for i, l in enumerate(t):
        if l.startswith("*SECTION_SOLID"):
            j = i + 1
            while t[j].startswith("$"):
                j += 1
            secs[int(t[j][0:10])] = int(t[j][10:20])
    for i, l in enumerate(t):
        if l.startswith("*PART"):
            j = i + 2
            while t[j].startswith("$"):
                j += 1
            parts[int(t[j][0:10])] = secs.get(int(t[j][10:20]))
    return parts


# ── L-1 흐름 목록 ────────────────────────────────────────────────────────────
def case_flow(binary, root):
    print("[L-1 흐름 목록이 둘째 줄로 접힌다]")
    d = box_dir(binary, root, "l1_strip")
    # 덱에 *MAT_ELASTIC 이 있다 — 셋째 칸이 둘째 줄로 접힌다
    cfg = {"model": "box.k", "output": "stripped.k",
           "keywords": ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "*CONTACT_AUTOMATIC_SINGLE_SURFACE", "*MAT_ELASTIC"]}
    txt = dump80(cfg, flow=True)
    check("PyYAML 폭 80 이 keywords 를 두 줄로 접었다", "\n  '*MAT_ELASTIC'" in txt or "\n  - " not in txt and txt.count("\n") > 3, txt)
    write(d, "strip.yaml", txt)
    rc, out = run(binary, d, ["strip", "strip.yaml"])
    kws = [l.split()[0] for l in open(os.path.join(d, "stripped.k"))] if os.path.exists(os.path.join(d, "stripped.k")) else []
    check("strip — rc 0 · 접힌 셋째 칸 *MAT_ELASTIC 도 뗐다", rc == 0 and "*MAT_ELASTIC" not in kws and "*NODE" in kws,
          (rc, [k for k in kws if k.startswith("*")], errs(out)))

    deck = os.path.join(KR, "examples", "merge", "three_layer.k")
    for mode in ("elform", "assemble"):
        dd = os.path.join(root, "l1_" + mode)
        os.makedirs(dd)
        shutil.copy(deck, os.path.join(dd, "three_layer.k"))
        write(dd, "cfg.yaml", "base_model: three_layer.k\noutput: out\noperations:\n  - type: elform\n"
                               "    target_elform: 2\n    target_pids: [2,\n      3]\n")
        rc, out = run(binary, dd, [mode, "cfg.yaml"])
        got = elforms(os.path.join(dd, "out.k"))
        check("%s target_pids '[2,\\n  3]' — 파트 2 · 3 만 ELFORM 2(파트 1 은 그대로)" % mode,
              rc == 0 and got is not None and got.get(2) == 2 and got.get(3) == 2 and got.get(1) != 2, (rc, got, errs(out)))


# ── L-2 접힌 평문 ────────────────────────────────────────────────────────────
def case_plain(binary, root):
    print("[L-2 접힌 평문 수식]")
    expr = "0.5 * sin(pi*x1/L1) * sin(pi*x2/L2) + 0.2 * sin(2*pi*x1/L1) * sin(2*pi*x2/L2) + 0.05 * x1/L1"
    cfg = {"base_model": "box.k", "output": "bent", "material": {"E": 210000, "nu": 0.3},
           "operations": [{"type": "bend", "target_pid": 1, "plane": "xy", "mode": "deform", "source": "formula",
                           "expression": expr}]}
    folded, wide = dump80(cfg), dump_wide(cfg)
    check("PyYAML 폭 80 이 expression 을 둘째 줄로 접었다", "\n      + 0.05" in folded or folded.count("\n") > wide.count("\n"),
          folded)
    for op in ("bend", "assemble"):
        h = {}
        for tag, txt in (("folded", folded), ("wide", wide)):
            d = box_dir(binary, root, "l2_%s_%s" % (op, tag))
            write(d, "bend.yaml", txt)
            rc, out = run(binary, d, [op, "bend.yaml"])
            h[tag] = (rc, deck_hash(os.path.join(d, "bent.k")))
        check("%s — 접은 YAML 과 한 줄 YAML 의 산출 덱이 같다" % op,
              h["folded"][0] == 0 and h["folded"] == h["wide"] and h["wide"][1] is not None, h)


# ── L-3 접힌 큰따옴표 ────────────────────────────────────────────────────────
def case_dq(binary, root):
    print("[L-3 끝 '\\' 로 이은 큰따옴표]")
    name = "아주긴한글출력파일이름입니다_결과물_최종본_수정_버전둘.k"
    d = box_dir(binary, root, "l3_relax")
    txt = dump80({"model": "box.k", "output": name, "level": 2, "mode": "explicit", "drterm": 100.0, "endtime": 1.0})
    check("PyYAML 이 output 을 '\\' 이어짐으로 접었다", "\\\n" in txt, txt)
    write(d, "relax.yaml", txt)
    rc, out = run(binary, d, ["relax", "relax.yaml"])
    bad = [f for f in os.listdir(d) if "\\" in f or '"' in f]
    check("relax — rc 0 · '%s' 가 생겼다 · 역슬래시 · 따옴표 든 이름 없음" % name[:10],
          rc == 0 and os.path.exists(os.path.join(d, name)) and not bad, (rc, sorted(os.listdir(d)), errs(out)))


# ── L-4 접힌 작은따옴표 제목 ─────────────────────────────────────────────────
def case_sq_title(binary, root):
    print("[L-4 둘째 줄로 접힌 작은따옴표 제목]")
    title = "Adhesive layer between the battery pouch and frame, reviewed by the QA team, status: approved"
    body = ("base_model: box.k\noutput: box_offset\noperations:\n  - type: offset\n    source_pid: 1\n"
            "    element_type: solid\n    thickness: 1.0\n    num_layers: 2\n    offset_direction: +z\n"
            "    connection_mode: tied\n    new_pid: 10\n"
            "    part_title: 'Adhesive layer between the battery pouch and frame, reviewed by the\n"
            "      QA team, status: approved'\n"
            "    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
            "           @MID@  7.85E-09  2.10E+05       0.3\n")
    if yaml is not None:
        check("PyYAML 이 이 YAML 을 한 제목으로 읽는다", yaml.safe_load(body)["operations"][0]["part_title"] == title)
    for op in ("offset", "assemble"):
        d = box_dir(binary, root, "l4_" + op)
        write(d, "offset.yaml", body)
        rc, out = run(binary, d, [op, "offset.yaml"])
        unk = [l for l in out.splitlines() if "모르는 키" in l]
        deck = open(os.path.join(d, "box_offset.k"), encoding="utf-8", errors="replace").read() if os.path.exists(
            os.path.join(d, "box_offset.k")) else ""
        check("%s — rc 0 · 모르는 키 경고 없음 · *PART 제목이 통째" % op,
              rc == 0 and not unk and ("*PART\n" + title + "\n") in deck, (rc, unk, errs(out)[:3]))


# ── L-5 블록 스칼라 내용 줄 ──────────────────────────────────────────────────
NOTES = "notes: |\n  Run: 2026-12-03 by QA\n  model: other_deck.k\n  output: should_not_be_used.k\n  lz: 3.0\n  E: 1.0\n"


def case_notes(binary, root):
    print("[L-5 'notes: |' 안의 줄을 키로 읽지 않는다]")
    for op in ("generate", "relax", "convert", "elform", "strip", "assemble", "squeeze", "section"):
        spec = SPECS[op]
        d = os.path.join(root, "l5_" + op)
        os.makedirs(d)
        for need in spec["needs"]:
            os.makedirs(os.path.dirname(os.path.join(d, need)), exist_ok=True)
            shutil.copy(os.path.join(KR, need), os.path.join(d, need))
        for fname, content in spec["files"].items():
            write(d, fname, content)
        for c in spec["cmds"][:-1]:
            rc0, out0 = run(binary, d, c.split()[1:])
            assert rc0 == 0, out0[-300:]
        args = spec["cmds"][-1].split()[1:]
        yf = [a for a in args if a.endswith(".yaml")][-1]

        def clear():
            for o in spec["outputs"]:
                if os.path.exists(os.path.join(d, o)) and o != yf:
                    os.remove(os.path.join(d, o))
        clear()   # 앞 명령의 산출(generate 의 demo_*)도 지우고 마지막 명령만 다시 — 그 산출만 견준다
        rc1, out1 = run(binary, d, args)
        ref = {o: deck_hash(os.path.join(d, o)) for o in spec["outputs"]}
        clear()
        txt = open(os.path.join(d, yf), encoding="utf-8").read().rstrip("\n") + "\n" + NOTES
        write(d, yf, txt)
        rc, out = run(binary, d, args)
        unk = [l for l in out.splitlines() if "모르는 키" in l]
        now = {o: deck_hash(os.path.join(d, o)) for o in spec["outputs"]}
        check("%s — rc %d 그대로 · 산출이 notes 없을 때와 같다 · 경고는 notes 한 줄" % (op, rc1),
              rc == rc1 == 0 and now == ref and not os.path.exists(os.path.join(d, "should_not_be_used.k"))
              and len(unk) == 1 and "notes" in unk[0], (rc1, rc, ref, now, unk, errs(out)[:3]))


# ── L-6 이을 수 없는 꼴 ──────────────────────────────────────────────────────
def case_reject(binary, root):
    print("[L-6 이을 수 없는 꼴은 rc 1]")
    sq = SPECS["squeeze"]["files"]["sq.yaml"]
    cases = [
        ("squeeze 'notes: v2\\n  E: 5.0'", "squeeze", sq.rstrip("\n") + "\nnotes: v2\n  E: 5.0\n", ["squeeze", "box.k", "c.yaml", "out"],
         ["out.k", "out.dynain"]),
        ("relax 닫히지 않은 큰따옴표", "relax", "model: box.k\noutput: \"r.k\nlevel: 2\n", ["relax", "c.yaml"], ["r.k"]),
        ("strip 닫히지 않은 '['", "strip", "model: box.k\noutput: s.k\nkeywords: ['*NODE',\n  '*MAT_ELASTIC'\n", ["strip", "c.yaml"], ["s.k"]),
        ("relax 평문 뒤 더 깊은 'key: v' 줄", "relax", "model: box.k\noutput: r.k\n  level: 2\n", ["relax", "c.yaml"], ["r.k"]),
        ("assemble 주석 뒤 더 깊은 줄", "assemble", "base_model: box.k # 모델\n  out\noutput: a\noperations:\n  - type: elform\n"
         "    target_elform: 2\n", ["assemble", "c.yaml"], ["a.k"]),
    ]
    for label, op, text, args, outs in cases:
        d = box_dir(binary, root, "l6_%d" % len(os.listdir(root)))
        write(d, "c.yaml", text)
        rc, out = run(binary, d, args)
        made = [o for o in outs if os.path.exists(os.path.join(d, o))]
        check("%s — rc 1 · 「YAML N번째 줄」 · 쓰지 않았다" % label,
              rc == 1 and re.search(r"YAML \d+번째 줄", out) is not None and not made, (rc, made, errs(out)[-2:]))


# ── L-7 squeeze 맨 위 E ──────────────────────────────────────────────────────
def case_squeeze_top_e(binary, root):
    print("[L-7 squeeze — material 뒤 맨 위 E 는 쓰지 않는다]")
    base = SPECS["squeeze"]["files"]["sq.yaml"]
    res = {}
    for tag, text in (("ref", base), ("top_e", base.rstrip("\n") + "\nE: 1.0\n")):
        d = box_dir(binary, root, "l7_" + tag)
        write(d, "sq.yaml", text)
        rc, out = run(binary, d, ["squeeze", "box.k", "sq.yaml", "out"])
        res[tag] = (rc, deck_hash(os.path.join(d, "out.dynain")),
                    [l for l in out.splitlines() if "모르는 키" in l])
    check("맨 위 E: 1.0 — 「모르는 키 E」 · 응력은 material E(210000) 그대로",
          res["top_e"][0] == 0 and res["top_e"][1] == res["ref"][1] and res["ref"][1] is not None
          and any(" E" in l for l in res["top_e"][2]), res)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    if yaml is None:
        print("PyYAML 이 없다 — 이 시험은 PyYAML 의 쓰기 꼴을 견준다")
        return 2
    root = tempfile.mkdtemp(prefix="ylog_")
    try:
        case_flow(binary, root)
        case_plain(binary, root)
        case_dq(binary, root)
        case_sq_title(binary, root)
        case_notes(binary, root)
        case_reject(binary, root)
        case_squeeze_top_e(binary, root)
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
