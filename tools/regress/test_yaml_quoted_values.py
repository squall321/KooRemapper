#!/usr/bin/env python3
# YAML 값을 감싼 따옴표를 벗기는 공통 규칙 회귀 시험 — section · 같은 꼴 일곱 · extract-parts · cleanup-nodes 의 따옴표 값 · 흐름 목록 칸
"""`section` · 같은 꼴 파서 일곱 · extract-parts · cleanup-nodes 의 YAML 값 따옴표 (2026-12-02).

왜 이 시험이 있나.

  다른 op(surfmesh · contact · cnrb2solid …)은 값을 감싼 따옴표를 벗기는데 `section` 만 남겼다.
  'model: "/path/a #1.k"' 가 '<yaml 폴더>/"/path/a #1.k"' 를 찾다 `Cannot open file` 로 끝났다(실측).
  공백 · ' #' 이 든 경로는 따옴표로 싸야 YAML 이 값으로 읽으므로, 그런 이름의 덱은 이 op 으로 열 길이 없었다.

  공통 규칙(include/util/YamlComment.h) —
    ① 따옴표 밖에서 공백 뒤 '#' 부터 주석(yamlStripComment) · 따옴표 안 ' #' 은 값이다
    ② 값을 감싼 큰 · 작은따옴표를 벗긴다(yamlDecodeQuotedScalar — 작은따옴표 안 '' 는 ' 하나)
  따옴표 없는 값은 예전과 같다(붙은 '#' 은 값 · 공백 뒤 '#' 은 주석).

  같은 줄(`trim(yamlStripComment(...))` — 따옴표를 벗기지 않는다)을 쓰던 일곱 op 도 같이 고쳤다 —
  foldsurface · refshell · stackwrap · linkage-fit · applyfold · surfview · stackdiagram(2026-11-07 에 YAML 폴더 기준 경로를
  함께 들인 여덟과 같은 묶음 — test_yaml_dir_paths 의 EIGHT). 예전엔 입력 경로를 따옴표째 찾다 rc=1 이었고, foldsurface 처럼
  입력이 없는 op 은 rc=0 으로 '"fold"_curve.csv' 같은 따옴표 든 이름의 파일을 썼다. 묶음 시험은 help 사례(tools/help/ops_help.py)를
  돌려, 입력 경로 값은 공백 · ' #' 든 이름의 사본 + 큰따옴표 + 뒤 주석으로, output 값은 작은따옴표로 바꿔 같은 산출 이름이 나오는지 본다.

  extract-parts · cleanup-nodes 는 따옴표는 벗겼지만 주석을 **줄 전체**에서 먼저 뗐다 — 줄 맨 앞이 키라 값의 따옴표를 인용으로
  보지 못해 따옴표 안 ' #' 을 주석으로 잘랐다. 'model: "a #1.k"' 는 '"a' 를 찾다 rc=1, 'output: "ex #2.k"' 는 **rc=0 으로 '"ex' 라는
  파일**을 썼고(가장 나쁜 꼴 — 조용히 틀린 이름), 목록 항목 '- "part #1 solid"' 는 '"part' 가 되어 고를 파트가 없었다(rc=1).
  흐름 목록 '["part #1*"]' 은 '[' 뒤 따옴표를 인용으로 봐 예전에도 됐다(E-5 — 고친 뒤에도 같은지 본다).

  흐름 목록 칸(2026-12-03) — 손으로 짠 흐름 목록 파서는 쉼표마다 갈랐다. 플랫폼 YAML 쓰기(PyYAML)가 실제로 내는
  "part_titles: ['part #1 solid', 'a, b', 한글]" 이 "'a" · "b'" 두 칸이 되어 extract-parts 가 rc 0 으로 파트 3 을 빼고 냈다
  (경고 한 줄뿐). 이제 칸은 따옴표 밖 쉼표에서만 가르고(작은따옴표 안 '' · 큰따옴표 안 역슬래시 이스케이프는 닫지 않는다) 칸마다 공통 규칙으로
  푼다(util/YamlComment.h 의 yamlFlowListItems). 같은 도우미를 쓰는 자리 — extract-parts · cleanup-nodes · strip ·
  contact(include · exclude) · assemble(strip keywords · contact include · exclude · fillet faces) · cclip(keywords) ·
  battery(batch.model_types · phase_modes). 따옴표 없는 흐름 목록은 예전과 같다(F-6).
  assemble 의 contact include · exclude · fillet faces 는 같은 한 줄이라 따로 돌리지 않는다(strip keywords 를 F-10 이 본다).

  따옴표 안 이스케이프(2026-12-03 · G) — 공통 yamlStripComment 가 닫는 따옴표를 첫 ' · " 에서 찾아 작은따옴표 안 '' · 큰따옴표 안
  \\" 뒤의 ' #' 을 주석으로 뗐다. "part_titles: ['it''s #1']" 이 "['it''s" 가 되어 rc 1(고를 파트 없음) — 흐름 목록 · 목록 항목 ·
  스칼라 값 모두. 이제 이스케이프는 따옴표를 닫지 않는다(모든 op 이 같은 도우미를 쓴다).

usage: test_yaml_quoted_values.py <KooRemapper 바이너리>
"""
import json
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

FAILS = []
# section 과 같은 줄로 값을 읽던 일곱 — section 은 위에서 따로 자세히 본다
FAMILY = ("foldsurface", "refshell", "stackwrap", "linkage-fit", "applyfold", "surfview", "stackdiagram")
KV = re.compile(r"^(\s*[A-Za-z_][\w.\-]*\s*:\s*)(\S.*)$")


def check(name, cond, detail=""):
    print("  %-62s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:300]) if detail else ""))


def run(binary, cwd, op, cfg):
    p = subprocess.run([binary, op, cfg], capture_output=True, text=True, timeout=600, cwd=cwd)
    return p.returncode, p.stdout + p.stderr


def write(path, lines):
    """YAML 줄을 그대로 쓴다 — 따옴표 · 주석을 시험이 직접 적는다."""
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def cube(path, x0=0.0):
    """단위 정육면체 HEX8 한 개(파트 1)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    L = ["*KEYWORD", "*NODE"]
    for i, (x, y, z) in enumerate(pts, start=1):
        L.append("%8d%16.9f%16.9f%16.9f" % (i, x + x0, y, z))
    L += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in range(1, 9)),
          "*PART", "p1", "%10d%10d%10d" % (1, 1, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10.4g%10.6g%10.4g" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def load(d, stem):
    p = os.path.join(d, stem + "_section.json")
    if not os.path.exists(p):
        return {}
    return json.load(open(p, encoding="utf-8"))


def deck_of(d, j, compare=False):
    """매니페스트의 덱 경로를 절대 경로로 — YAML 을 작업 폴더에서 이름만으로 주면 상대 경로로 적힌다."""
    v = (j.get("compare", {}) if compare else j).get("deck")
    return os.path.normpath(os.path.join(d, v)) if v else None


def quoted_names(d):
    """따옴표가 든 이름으로 남은 파일 — 따옴표를 값에 남기면 이런 이름이 생긴다."""
    bad = []
    for root, _dirs, files in os.walk(d):
        bad += [os.path.join(root, f) for f in files if '"' in f]
    return bad


def section_cases(binary, d):
    sp = "d a #1"                                   # 공백 · ' #' 이 든 폴더
    model = os.path.join(d, sp, "box #1.k")
    comp = os.path.join(d, sp, "cmp #2.k")
    cube(model)
    cube(comp, x0=0.25)

    # ── Q-1: 큰따옴표 model — 공백 · ' #' 든 경로(상대 · 절대) ──
    write(os.path.join(d, "q1.yaml"), ['model: "%s/box #1.k"' % sp, 'output: "o1"'])
    rc, out = run(binary, d, "section", "q1.yaml")
    j = load(d, "o1")
    check("Q-1 큰따옴표 model(공백 · ' #') — rc=0", rc == 0, out[-300:])
    check("Q-1 덱 = 따옴표 뗀 경로", deck_of(d, j) == model, j.get("deck"))
    write(os.path.join(d, "q1b.yaml"), ['model: "%s"' % model, 'output: o1b'])
    rc, out = run(binary, d, "section", "q1b.yaml")
    check("Q-1b 큰따옴표 절대 경로(2026-12-02 실측 꼴) — rc=0",
          rc == 0 and deck_of(d, load(d, "o1b")) == model, out[-300:])

    # ── Q-2: 큰따옴표 compare ──
    write(os.path.join(d, "q2.yaml"), ['model: "%s/box #1.k"' % sp, 'compare: "%s/cmp #2.k"' % sp,
                                       "output: o2", "axis: z", "at: 0.5"])
    rc, out = run(binary, d, "section", "q2.yaml")
    j = load(d, "o2")
    check("Q-2 큰따옴표 compare — rc=0", rc == 0, out[-300:])
    check("Q-2 compare 덱 = 따옴표 뗀 경로", deck_of(d, j, compare=True) == comp,
          j.get("compare", {}).get("deck"))

    # ── Q-3: 작은따옴표 — model · output 둘 다 ──
    write(os.path.join(d, "q3.yaml"), ["model: '%s/box #1.k'" % sp, "output: 'o s #3'"])
    rc, out = run(binary, d, "section", "q3.yaml")
    check("Q-3 작은따옴표 — rc=0", rc == 0, out[-300:])
    check("Q-3 산출 이름 = 'o s #3_section.json'(따옴표 없이)",
          os.path.exists(os.path.join(d, "o s #3_section.json")) and
          deck_of(d, load(d, "o s #3")) == model, os.listdir(d))

    # ── Q-4: 따옴표 없는 값은 예전 그대로 ──
    plain = os.path.join(d, "plain dir", "box#4.k")
    cube(plain)
    write(os.path.join(d, "q4.yaml"), ["model: plain dir/box#4.k", "output: o#4"])
    rc, out = run(binary, d, "section", "q4.yaml")
    check("Q-4 따옴표 없는 경로(가운데 공백 · 붙은 '#') — rc=0", rc == 0, out[-300:])
    check("Q-4 덱 · 산출 이름이 적은 그대로",
          deck_of(d, load(d, "o#4")) == plain, load(d, "o#4").get("deck"))
    write(os.path.join(d, "q4b.yaml"), ["model: plain dir/box#4.k   # 모델", "output: o4b # 산출"])
    rc, out = run(binary, d, "section", "q4b.yaml")
    check("Q-4b 따옴표 없는 값의 ' #' 은 여전히 주석",
          rc == 0 and deck_of(d, load(d, "o4b")) == plain, out[-300:])

    write(os.path.join(d, "q4c.yaml"), ["model: plain dir/box#4.k", 'output: "o4c"'])
    rc, out = run(binary, d, "section", "q4c.yaml")
    check("Q-4c 따옴표 없는 model + 큰따옴표 output → 'o4c_section.json'",
          rc == 0 and os.path.exists(os.path.join(d, "o4c_section.json")), os.listdir(d))

    # ── Q-5: 따옴표 값 뒤 주석 ──
    write(os.path.join(d, "q5.yaml"), ['model: "%s/box #1.k"   # 모델 — 따옴표 뒤 주석' % sp,
                                       'output: "o #5"  # 산출'])
    rc, out = run(binary, d, "section", "q5.yaml")
    check("Q-5 따옴표 값 뒤 주석 — rc=0", rc == 0, out[-300:])
    check("Q-5 덱 · 산출 이름에 주석 · 따옴표가 없다",
          deck_of(d, load(d, "o #5")) == model, os.listdir(d))

    # ── Q-6: 공통 도우미가 하는 나머지 — 따옴표 친 낱말 · 수, 작은따옴표 안 '' ──
    write(os.path.join(d, "q6.yaml"), ['model: "%s/box #1.k"' % sp, "output: o6",
                                       'axis: "z"', "at: '0.25'"])
    rc, out = run(binary, d, "section", "q6.yaml")
    j = load(d, "o6")
    check("Q-6 axis: \"z\" · at: '0.25' 를 읽는다",
          rc == 0 and j.get("axis") == "z" and abs(float(j.get("at", -1)) - 0.25) < 1e-12,
          (rc, j.get("axis"), j.get("at"), out[-200:]))
    apos = os.path.join(d, "it's.k")
    cube(apos)
    write(os.path.join(d, "q6b.yaml"), ["model: 'it''s.k'", "output: o6b"])
    rc, out = run(binary, d, "section", "q6b.yaml")
    check("Q-6b 작은따옴표 안 '' 는 ' 하나", rc == 0 and deck_of(d, load(d, "o6b")) == apos,
          out[-300:])

    # ── Q-7: 빈 따옴표 값은 주지 않은 것 — '\"\"' 경로를 찾지 않는다 ──
    write(os.path.join(d, "q7.yaml"), ['model: ""', "output: o7"])
    rc, out = run(binary, d, "section", "q7.yaml")
    check("Q-7 model: \"\" → rc=1 'model: 이 필요하다'", rc == 1 and "model: 이 필요하다" in out,
          out[-300:])

    check("Q-8 따옴표가 든 이름의 파일을 만들지 않았다", not quoted_names(d), quoted_names(d))


def family_case(binary, root, spec):
    """help 사례를 돌린 뒤 대상 YAML 의 입력 경로 · output 값을 따옴표로 바꿔 다시 돌린다."""
    name = spec["name"]
    tmp = os.path.join(root, name)
    os.makedirs(tmp)
    target = [a for a in spec["cmds"][-1].split() if a.endswith((".yaml", ".yml"))][-1]
    for need in spec["needs"]:
        os.makedirs(os.path.dirname(os.path.join(tmp, need)), exist_ok=True)
        shutil.copy(os.path.join(KR, need), os.path.join(tmp, need))
    for fname, content in spec["files"].items():
        # 값이 가리키는 리포 파일도 옮긴다(applyfold 의 groups · linkage-fit 의 folded 는 needs 에 없다)
        for ln in content.split("\n"):
            m = KV.match(ln)
            v = m.group(2).strip() if m else ""
            if "/" in v and os.path.isfile(os.path.join(KR, v)) and not os.path.exists(os.path.join(tmp, v)):
                os.makedirs(os.path.dirname(os.path.join(tmp, v)), exist_ok=True)
                shutil.copy(os.path.join(KR, v), os.path.join(tmp, v))
        with open(os.path.join(tmp, fname), "w", newline="\n", encoding="utf-8") as f:
            f.write(content)
    for c in spec["cmds"][:-1]:
        p = subprocess.run([binary] + c.split()[1:], cwd=tmp, capture_output=True, text=True, timeout=600)
        if p.returncode != 0:
            check("%s 앞 명령 rc=0 (%s)" % (name, c), False, (p.stdout + p.stderr)[-300:])
            return
    out_lines, inputs, outputs = [], [], 0
    for ln in spec["files"][target].split("\n"):
        m = KV.match(ln)
        if not m:
            out_lines.append(ln)
            continue
        key, v = m.group(1).strip().rstrip(":").strip(), m.group(2).rstrip()
        if os.path.isfile(os.path.join(tmp, v)):
            stem, ext = os.path.splitext(v)
            nv = stem + " x #1" + ext                     # 공백 · ' #' 이 든 이름의 사본
            shutil.copy(os.path.join(tmp, v), os.path.join(tmp, nv))
            out_lines.append('%s"%s"   # 입력' % (m.group(1), nv))
            inputs.append(key)
        elif key == "output":
            out_lines.append("%s'%s'" % (m.group(1), v))
            outputs += 1
        else:
            out_lines.append(ln)
    with open(os.path.join(tmp, target), "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(out_lines))
    p = subprocess.run([binary] + spec["cmds"][-1].split()[1:], cwd=tmp, capture_output=True, text=True,
                       timeout=600)
    what = "+".join(inputs + (["output"] if outputs else []))
    check("%s 따옴표 값(%s) — rc=0" % (name, what), p.returncode == 0,
          [l for l in (p.stdout + p.stderr).splitlines() if "ERROR" in l][-1:])
    missing = [o for o in spec["outputs"] if not os.path.exists(os.path.join(tmp, o))]
    check("%s 산출 이름이 따옴표 없이 같다 %s" % (name, spec["outputs"]), not missing and not quoted_names(tmp),
          (missing, quoted_names(tmp)))


def report_of(path):
    try:
        return json.load(open(path, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def extract_cleanup_cases(binary, d):
    """extract-parts · cleanup-nodes — 값 · 목록 항목의 따옴표 안 ' #' 은 값, 따옴표 밖 ' #' 은 주석."""
    sp = "in #1"
    asm = os.path.join(d, sp, "asm #1.k")
    os.makedirs(os.path.join(d, sp))
    os.makedirs(os.path.join(d, "plain"))
    src = open(os.path.join(KR, "examples", "extract-parts", "assembly.k"), encoding="utf-8").read()
    assert "\npart one solid\n" in src
    src = src.replace("\npart one solid\n", "\npart #1 solid\n")      # 제목에 ' #' 이 든 파트(PID 1)
    for folder, name in ((sp, "asm #1.k"), ("plain", "asm.k")):
        with open(os.path.join(d, folder, name), "w", newline="\n", encoding="utf-8") as f:
            f.write(src)
        shutil.copy(os.path.join(KR, "examples", "extract-parts", "part2_include.k"), os.path.join(d, folder))
    demo = os.path.join(KR, "examples", "cleanup-nodes", "cleanup_demo.k")
    shutil.copy(demo, os.path.join(d, sp, "demo #1.k"))
    shutil.copy(demo, os.path.join(d, "demo.k"))

    # ── E: extract-parts ──
    write(os.path.join(d, "e1.yaml"), ['model: "%s/asm #1.k"' % sp, 'output: "ex #1.k"   # 산출', "parts: [1]",
                                       'report: "er #1.json"'])
    rc, out = run(binary, d, "extract-parts", "e1.yaml")
    check("E-1 큰따옴표 model · output · report(' #') — rc=0", rc == 0, out[-300:])
    check("E-1 산출 'ex #1.k' · 보고 'er #1.json' (따옴표 · 주석 없이)",
          os.path.exists(os.path.join(d, "ex #1.k")) and report_of(os.path.join(d, "er #1.json")).get("ok") is True,
          os.listdir(d))
    write(os.path.join(d, "e1b.yaml"), ["model: plain/asm.k", 'output: "ex #1b.k"', "parts: [1]"])
    rc, out = run(binary, d, "extract-parts", "e1b.yaml")
    check("E-1b 따옴표 output 만 — 예전엔 rc=0 으로 '\"ex' 를 썼다",
          rc == 0 and os.path.exists(os.path.join(d, "ex #1b.k")), (rc, os.listdir(d)))
    write(os.path.join(d, "e2.yaml"), ["model: plain/asm.k", "output: e2.k", "report: e2.json", "part_titles:",
                                       '  - "part #1 solid"   # 제목에 #'])
    rc, out = run(binary, d, "extract-parts", "e2.yaml")
    check("E-2 큰따옴표 목록 항목 '- \"part #1 solid\"' → 파트 1", rc == 0 and
          report_of(os.path.join(d, "e2.json")).get("parts_selected") == [1], out[-300:])
    write(os.path.join(d, "e3.yaml"), ["model: plain/asm.k", "output: e3.k", "report: e3.json", "part_titles:",
                                       "  - 'part #1 solid'"])
    rc, out = run(binary, d, "extract-parts", "e3.yaml")
    check("E-3 작은따옴표 목록 항목 → 파트 1", rc == 0 and
          report_of(os.path.join(d, "e3.json")).get("parts_selected") == [1], out[-300:])
    write(os.path.join(d, "e4.yaml"), ["model: plain/asm.k", "output: e4.k   # 산출 #2", "report: e4.json",
                                       "part_titles:", "  - part*solid*   # 메모 #3"])
    rc, out = run(binary, d, "extract-parts", "e4.yaml")
    check("E-4 따옴표 없는 ' #' 은 주석(값 · 목록 항목) → e4.k · 파트 1, 2", rc == 0 and
          os.path.exists(os.path.join(d, "e4.k")) and
          report_of(os.path.join(d, "e4.json")).get("parts_selected") == [1, 2], out[-300:])
    write(os.path.join(d, "e5.yaml"), ["model: plain/asm.k", "output: e5.k", "report: e5.json",
                                       'part_titles: ["part #1*"]   # 흐름 목록'])
    rc, out = run(binary, d, "extract-parts", "e5.yaml")
    check("E-5 흐름 목록의 따옴표 항목(' #') → 파트 1", rc == 0 and
          report_of(os.path.join(d, "e5.json")).get("parts_selected") == [1], out[-300:])

    # ── C: cleanup-nodes ──
    write(os.path.join(d, "c1.yaml"), ['model: "%s/demo #1.k"' % sp, 'output: "cl #1.k"   # 산출', "mode: safe",
                                       'report: "cr #1.json"'])
    rc, out = run(binary, d, "cleanup-nodes", "c1.yaml")
    check("C-1 큰따옴표 model · output · report(' #') — rc=0", rc == 0, out[-300:])
    check("C-1 산출 'cl #1.k' · 보고 'cr #1.json'",
          os.path.exists(os.path.join(d, "cl #1.k")) and os.path.exists(os.path.join(d, "cr #1.json")), os.listdir(d))
    write(os.path.join(d, "c2.yaml"), ["model: demo.k", "output: 'cl #2.k'", "mode: safe"])
    rc, out = run(binary, d, "cleanup-nodes", "c2.yaml")
    check("C-2 작은따옴표 output 만 — 예전엔 rc=0 으로 \"'cl\" 을 썼다",
          rc == 0 and os.path.exists(os.path.join(d, "cl #2.k")), (rc, os.listdir(d)))
    write(os.path.join(d, "c3.yaml"), ["model: demo.k", "output: c3.k", "mode: safe", "report: c3.json",
                                       "keep_referenced_by:", '  - "*CONSTRAINED_NODAL_RIGID_BODY"   # 강체 #2'])
    rc, out = run(binary, d, "cleanup-nodes", "c3.yaml")
    check("C-3 큰따옴표 목록 항목 + 뒤 주석 → kept_by 에 강체",
          rc == 0 and "*CONSTRAINED_NODAL_RIGID_BODY" in report_of(os.path.join(d, "c3.json")).get("kept_by", {}),
          out[-300:])
    write(os.path.join(d, "c4.yaml"), ["model: demo.k", "output: c4.k   # 산출 #2", "mode: safe", "report: c4.json",
                                       "keep_referenced_by:", "  - CONSTRAINED_NODAL_RIGID_BODY # 강체"])
    rc, out = run(binary, d, "cleanup-nodes", "c4.yaml")
    check("C-4 따옴표 없는 ' #' 은 주석(값 · 목록 항목)",
          rc == 0 and os.path.exists(os.path.join(d, "c4.k")) and
          "*CONSTRAINED_NODAL_RIGID_BODY" in report_of(os.path.join(d, "c4.json")).get("kept_by", {}), out[-300:])

    check("E/C 따옴표가 든 이름의 파일을 만들지 않았다", not quoted_names(d) and
          not [f for f in os.listdir(d) if f.startswith("'")], quoted_names(d))


def title_deck(folder, t1, t2, t3):
    """extract-parts 예제 덱(파트 1 · 3 주 덱, 파트 2 인클루드)의 파트 제목을 바꿔 쓴다."""
    os.makedirs(folder)
    src = open(os.path.join(KR, "examples", "extract-parts", "assembly.k"), encoding="utf-8").read()
    inc = open(os.path.join(KR, "examples", "extract-parts", "part2_include.k"), encoding="utf-8").read()
    assert "\npart one solid\n" in src and "\npart three shell\n" in src and "\npart two solid in include\n" in inc
    src = src.replace("\npart one solid\n", "\n%s\n" % t1).replace("\npart three shell\n", "\n%s\n" % t3)
    with open(os.path.join(folder, "asm.k"), "w", newline="\n", encoding="utf-8") as f:
        f.write(src)
    with open(os.path.join(folder, "part2_include.k"), "w", newline="\n", encoding="utf-8") as f:
        f.write(inc.replace("\npart two solid in include\n", "\n%s\n" % t2))


def two_part_deck(path, names):
    """나란한 HEX8 정육면체 파트 둘(이름 names) — contact include 가 이름으로 고른다."""
    L = ["*KEYWORD", "*NODE"]
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    for k in range(len(names)):
        for i, (x, y, z) in enumerate(pts, start=1):
            L.append("%8d%16.9f%16.9f%16.9f" % (8 * k + i, x + k, y, z))
    L.append("*ELEMENT_SOLID")
    for k in range(len(names)):
        L.append("%8d%8d" % (k + 1, k + 1) + "".join("%8d" % (8 * k + i) for i in range(1, 9)))
    for k, nm in enumerate(names):
        L += ["*PART", nm, "%10d%10d%10d" % (k + 1, 1, 1)]
    L += ["*SECTION_SOLID", "%10d%10d" % (1, 1),
          "*MAT_ELASTIC", "%10d%10.4g%10.6g%10.4g" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
    with open(path, "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def flow_list_cases(binary, d):
    """흐름 목록 칸 — 따옴표 안 쉼표는 칸의 글자, 칸마다 공통 규칙으로 푼다(yamlFlowListItems)."""
    title_deck(os.path.join(d, "d1"), "part #1 solid", "한글", "a, b")          # 플랫폼이 쓴 예 그대로
    title_deck(os.path.join(d, "d2"), "part #1, solid", "it's, ok", "a, b")
    title_deck(os.path.join(d, "p"), "part one solid", "part two solid in include", "part three shell")

    def ep(tag, folder, lines):
        write(os.path.join(d, tag + ".yaml"), ["model: %s/asm.k" % folder, "output: %s.k" % tag,
                                              "report: %s.json" % tag] + lines)
        rc, out = run(binary, d, "extract-parts", tag + ".yaml")
        return rc, out, report_of(os.path.join(d, tag + ".json")).get("parts_selected")

    def ok_sel(rc, out, sel, want):
        return rc == 0 and sel == want and "맞는 파트가 없다" not in out

    rc, out, sel = ep("f1", "d2", ["part_titles: ['a, b']"])
    check("F-1 작은따옴표 칸 안 쉼표 ['a, b'] → 파트 3", ok_sel(rc, out, sel, [3]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f2", "d2", ['part_titles: ["a, b"]'])
    check('F-2 큰따옴표 칸 안 쉼표 ["a, b"] → 파트 3', ok_sel(rc, out, sel, [3]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f3", "d2", ["part_titles: ['it''s, ok']"])
    check("F-3 작은따옴표 안 '' + 쉼표 ['it''s, ok'] → 파트 2(인클루드)", ok_sel(rc, out, sel, [2]),
          (rc, sel, out[-300:]))
    rc, out, sel = ep("f4", "d2", ["part_titles: ['part #1, solid']   # 주석 #2"])
    check("F-4 따옴표 칸 안 ' #' + 쉼표 + 뒤 주석 → 파트 1", ok_sel(rc, out, sel, [1]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f5", "d1", ["part_titles: ['part #1 solid', 'a, b', 한글]"])
    check("F-5 플랫폼 꼴 ['part #1 solid', 'a, b', 한글] → 파트 1, 2, 3(예전 rc 0 으로 3 을 뺐다)",
          ok_sel(rc, out, sel, [1, 2, 3]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f6", "p", ["part_titles: [part one*, part three*]"])
    check("F-6 따옴표 없는 흐름 목록은 그대로 [part one*, part three*] → 1, 3", ok_sel(rc, out, sel, [1, 3]),
          (rc, sel, out[-300:]))
    rc, out, sel = ep("f6b", "p", ["parts: [1, 3]"])
    check("F-6b 따옴표 없는 수 목록 parts: [1, 3] → 1, 3", ok_sel(rc, out, sel, [1, 3]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f6c", "d1", ["part_titles: [한글, part*]"])
    check("F-6c 따옴표 없는 비 ASCII 칸 [한글, part*] → 1, 2", ok_sel(rc, out, sel, [1, 2]), (rc, sel, out[-300:]))
    rc, out, sel = ep("f7", "d2", ["""part_titles: [ "a, b" , 'it''s, ok' ,"part #1, solid"]"""])
    check("F-7 칸 앞뒤 공백 · 두 따옴표 섞음 → 1, 2, 3", ok_sel(rc, out, sel, [1, 2, 3]), (rc, sel, out[-300:]))

    # cleanup-nodes — 키워드에 쉼표가 들 일은 없다. 칸이 공통 규칙(큰따옴표 \u 이스케이프)으로 풀리는지 본다
    shutil.copy(os.path.join(KR, "examples", "cleanup-nodes", "cleanup_demo.k"), os.path.join(d, "demo.k"))
    write(os.path.join(d, "fc.yaml"), ["model: demo.k", "output: fc.k", "mode: safe", "report: fc.json",
                                       """keep_referenced_by: ["*CONSTRAINED\\u005FNODAL_RIGID_BODY", 'x, y']"""])
    rc, out = run(binary, d, "cleanup-nodes", "fc.yaml")
    check("F-8 cleanup-nodes 흐름 목록 칸 \\u005F 를 푼다 → kept_by 에 강체",
          rc == 0 and "*CONSTRAINED_NODAL_RIGID_BODY" in report_of(os.path.join(d, "fc.json")).get("kept_by", {}),
          out[-300:])

    # strip · assemble(strip) — keywords 흐름 목록(지울 키워드). '\u005F' 칸이 풀려야 *ELEMENT_SOLID 를 지운다
    two_part_deck(os.path.join(d, "two.k"), ["a, b", "c"])
    kw = """keywords: ["*NODE", "*ELEMENT\\u005FSOLID", 'x, y']"""
    write(os.path.join(d, "fs.yaml"), ["model: two.k", "output: fs.k", kw])
    rc, out = run(binary, d, "strip", "fs.yaml")
    body = open(os.path.join(d, "fs.k"), encoding="utf-8").read() if os.path.exists(os.path.join(d, "fs.k")) else ""
    check("F-9 strip keywords 칸을 풀어 *NODE · *ELEMENT_SOLID 를 지운다",
          rc == 0 and body and "*NODE" not in body and "*ELEMENT_SOLID" not in body and "*PART" in body, out[-300:])
    write(os.path.join(d, "fa.yaml"), ["base_model: two.k", "output: fa", "operations:", "  - type: strip",
                                       "    " + kw])
    rc, out = run(binary, d, "assemble", "fa.yaml")
    body = open(os.path.join(d, "fa.k"), encoding="utf-8").read() if os.path.exists(os.path.join(d, "fa.k")) else ""
    check("F-10 assemble strip keywords 도 같다",
          rc == 0 and body and "*NODE" not in body and "*ELEMENT_SOLID" not in body and "*PART" in body, out[-300:])

    # contact include — 이름 'a, b' 인 파트를 고른다(예전엔 "'a" · "b'" 로 아무것도 못 골라 경고 뒤 rc 0)
    for tag, inc in (("ft", "['a, b']"), ("ft2", '["a, b"]')):
        write(os.path.join(d, tag + ".yaml"), ["model: two.k", "output: %s.k" % tag, "contacts:",
                                              "  - action: detect", "    include: %s" % inc])
        rc, out = run(binary, d, "contact", tag + ".yaml")
        check("F-11 contact include: %s → 파트 하나를 고른다" % inc,
              rc == 0 and "Part selection: 1 target" in out and "no target parts matched" not in out, out[-300:])

    # cclip keywords — help 사례의 판(파트 제목만 'clip, a')을 auto + keywords 로 고른다(예전엔 rc 1 'no target parts')
    spec = {sp["name"]: sp for sp in OPS}["cclip"]
    board = spec["files"]["board.yaml"].replace("part_title: CCLIP_ANT_01", "part_title: clip, a")
    assert board != spec["files"]["board.yaml"]
    cfg = spec["files"]["cclip.yaml"].replace("  - pid: 2\n", "  - auto: true\n    keywords: ['clip, a']\n")
    assert cfg != spec["files"]["cclip.yaml"]
    with open(os.path.join(d, "board.yaml"), "w", newline="\n", encoding="utf-8") as f:
        f.write(board)
    with open(os.path.join(d, "cclip.yaml"), "w", newline="\n", encoding="utf-8") as f:
        f.write(cfg)
    p = subprocess.run([binary, "generate", "box", "board.yaml"], cwd=d, capture_output=True, text=True, timeout=600)
    rc, out = run(binary, d, "cclip", "cclip.yaml")
    check("F-12 cclip keywords: ['clip, a'] → 'clip, a' 파트를 고른다",
          p.returncode == 0 and rc == 0 and "auto-detected clip: PID 2" in out, out[-300:])

    # battery batch.model_types — 따옴표 친 칸(PyYAML 은 'yes' 같은 낱말을 따옴표로 쓴다)이 따옴표째 종류가 됐다
    src = open(os.path.join(KR, "examples", "battery", "swell", "stacked", "stacked_swell.yaml"), encoding="utf-8").read()
    assert "output: battery_stacked_swell" in src
    bd = os.path.join(d, "bat")
    os.makedirs(bd)
    with open(os.path.join(bd, "b.yaml"), "w", newline="\n", encoding="utf-8") as f:
        f.write(src.replace("output: battery_stacked_swell", "output: bt") +
                """\nbatch:\n  model_types: ['stacked', "wound"]   # 주석\n  phases: [1]\n""")
    rc, out = run(binary, bd, "battery", "b.yaml")
    made = sorted(f for f in os.listdir(bd) if f.endswith(".k"))
    check("F-13 battery batch.model_types: ['stacked', \"wound\"] → 덱 둘(종류 이름)",
          rc == 0 and made == ["bt_stacked_tier0_phase1.k", "bt_wound_tier0_phase1.k"], (rc, made, out[-300:]))


def escaped_quote_cases(binary, d):
    """따옴표 안 이스케이프(작은따옴표 '' · 큰따옴표 \\") 뒤의 ' #' 도 값이다 — 공통 yamlStripComment(2026-12-03).

    예전엔 닫는 따옴표를 첫 ' · " 에서 찾아 'it''s #1' 이 ' #' 에서 잘렸다 — 흐름 목록은 "['it''s" 로 칸이 깨져
    고를 파트가 없었고, 목록 항목 · 스칼라 값도 같은 자리에서 잘렸다."""
    title_deck(os.path.join(d, "t"), "it's #1", 'say "hi" #2', "plain three")
    pre = os.path.join(d, "it's #5.k")
    cube(pre)

    def ep(tag, lines):
        write(os.path.join(d, tag + ".yaml"), ["model: t/asm.k", "output: %s.k" % tag, "report: %s.json" % tag] + lines)
        rc, out = run(binary, d, "extract-parts", tag + ".yaml")
        return rc, out, report_of(os.path.join(d, tag + ".json")).get("parts_selected")

    rc, out, sel = ep("g1", ["part_titles: ['it''s #1']   # 흐름 목록"])
    check("G-1 흐름 목록 ['it''s #1'] → 파트 1", rc == 0 and sel == [1], (rc, sel, out[-300:]))
    rc, out, sel = ep("g2", ["part_titles:", "  - 'it''s #1'   # 목록 항목"])
    check("G-2 목록 항목 - 'it''s #1' → 파트 1", rc == 0 and sel == [1], (rc, sel, out[-300:]))
    rc, out, sel = ep("g3", ['part_titles: ["say \\"hi\\" #2"]   # 흐름 목록'])
    check('G-3 흐름 목록 ["say \\"hi\\" #2"] → 파트 2(인클루드)', rc == 0 and sel == [2], (rc, sel, out[-300:]))
    rc, out, sel = ep("g4", ["part_titles:", '  - "say \\"hi\\" #2"   # 목록 항목'])
    check('G-4 목록 항목 - "say \\"hi\\" #2" → 파트 2', rc == 0 and sel == [2], (rc, sel, out[-300:]))
    rc, out, sel = ep("g4b", ["part_titles: ['it''s #1', \"say \\\"hi\\\" #2\", plain*]   # 섞음"])
    check("G-4b 흐름 목록 섞음 → 파트 1, 2, 3", rc == 0 and sel == [1, 2, 3], (rc, sel, out[-300:]))

    # 스칼라 값 — section model 의 작은따옴표 안 '' 뒤 ' #'
    write(os.path.join(d, "g5.yaml"), ["model: 'it''s #5.k'   # 모델", "output: g5"])
    rc, out = run(binary, d, "section", "g5.yaml")
    check("G-5 스칼라 model: 'it''s #5.k' → 그 덱", rc == 0 and deck_of(d, load(d, "g5")) == pre, out[-300:])

    # contact include 목록 항목(t.substr(1) 꼴 파서) — 이름 "it's #1" 파트를 고른다
    two_part_deck(os.path.join(d, "two.k"), ["it's #1", "c"])
    write(os.path.join(d, "g6.yaml"), ["model: two.k", "output: g6.k", "contacts:", "  - action: detect",
                                       "    include:", "      - 'it''s #1'   # 이름"])
    rc, out = run(binary, d, "contact", "g6.yaml")
    check("G-6 contact include 목록 항목 - 'it''s #1' → 파트 하나",
          rc == 0 and "Part selection: 1 target" in out and "no target parts matched" not in out, out[-300:])
    write(os.path.join(d, "g7.yaml"), ["model: two.k", "output: g7.k", "contacts:", "  - action: detect",
                                       "    include: ['it''s #1']"])
    rc, out = run(binary, d, "contact", "g7.yaml")
    check("G-7 contact include: ['it''s #1'] → 파트 하나",
          rc == 0 and "Part selection: 1 target" in out and "no target parts matched" not in out, out[-300:])


def main():
    if len(sys.argv) < 2:
        print("usage: test_yaml_quoted_values.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    if not os.path.exists(binary):
        print("binary not found")
        return 2

    d = tempfile.mkdtemp(prefix="yq_")
    try:
        print("[section]")
        section_cases(binary, d)
        print("[같은 꼴 파서 일곱 — help 사례]")
        specs = {sp["name"]: sp for sp in OPS}
        for name in FAMILY:
            family_case(binary, os.path.join(d, "family"), specs[name])
        print("[extract-parts · cleanup-nodes — 줄 전체가 아니라 값에서 주석을 뗀다]")
        os.makedirs(os.path.join(d, "ec"))
        extract_cleanup_cases(binary, os.path.join(d, "ec"))
        print("[흐름 목록 칸 — 따옴표 안 쉼표는 칸의 글자]")
        os.makedirs(os.path.join(d, "fl"))
        flow_list_cases(binary, os.path.join(d, "fl"))
        print("[따옴표 안 이스케이프 뒤 ' #' — 작은따옴표 '' · 큰따옴표 \\\"]")
        os.makedirs(os.path.join(d, "eq"))
        escaped_quote_cases(binary, os.path.join(d, "eq"))
    finally:
        shutil.rmtree(d, ignore_errors=True)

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
