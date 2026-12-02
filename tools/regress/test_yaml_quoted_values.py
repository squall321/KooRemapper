#!/usr/bin/env python3
# YAML 값을 감싼 따옴표를 벗기는 공통 규칙 회귀 시험 — section 이 따옴표째 경로로 읽던 것을 막는다
"""`section` YAML 값의 따옴표 (2026-12-02).

왜 이 시험이 있나.

  다른 op(surfmesh · contact · cnrb2solid …)은 값을 감싼 따옴표를 벗기는데 `section` 만 남겼다.
  'model: "/path/a #1.k"' 가 '<yaml 폴더>/"/path/a #1.k"' 를 찾다 `Cannot open file` 로 끝났다(실측).
  공백 · ' #' 이 든 경로는 따옴표로 싸야 YAML 이 값으로 읽으므로, 그런 이름의 덱은 이 op 으로 열 길이 없었다.

  공통 규칙(include/util/YamlComment.h) —
    ① 따옴표 밖에서 공백 뒤 '#' 부터 주석(yamlStripComment) · 따옴표 안 ' #' 은 값이다
    ② 값을 감싼 큰 · 작은따옴표를 벗긴다(yamlDecodeQuotedScalar — 작은따옴표 안 '' 는 ' 하나)
  따옴표 없는 값은 예전과 같다(붙은 '#' 은 값 · 공백 뒤 '#' 은 주석).

usage: test_yaml_quoted_values.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

FAILS = []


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
