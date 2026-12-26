#!/usr/bin/env python3
# 큰따옴표 YAML 값의 이스케이프(\uXXXX)를 op 마다 푸는지 보는 회귀 시험 — pyKooCAE 가 비 ASCII 경로를 쓰는 꼴 그대로
"""큰따옴표 값의 이스케이프 — 옛 op 서른쯤의 따옴표 벗기기를 공통 규칙으로 (2026-12-03).

왜 이 시험이 있나.

  pyKooCAE 의 YAML 쓰기(platform/integrations/pykoocae/kooremapper_module.py 의 _IndentDumper · yaml.dump 에 allow_unicode 가 없다)는
  비 ASCII 경로를 큰따옴표 + 이스케이프로 쓴다 — '한글 dir/a.k' 는 '"\\uD55C\\uAE00 dir/a.k"'. 옛 op 서른쯤은 저마다의 stripQuotes 로
  바깥 따옴표만 벗겨 '\\uD55C\\uAE00 dir/a.k' 라는 글자 그대로의 파일을 찾다 rc 1 이었다(출력 경로면 그런 이름의 폴더를 찾았다).
  이제 값은 공통 규칙(util/YamlComment.h 의 yamlDecodeQuotedScalar)으로 푼다 — 따옴표 없는 값 · 이스케이프 없는 작은따옴표 값은
  예전과 같다.

무엇을 보나 — 바꾼 op 마다 help 사례(tools/help/ops_help.py)를 돌린다.
  ① 대상 YAML 에서 기존 파일을 가리키는 값(입력)을 찾아, 그 파일이 있는 폴더의 파일들을 '한글 dir/' 로 복사하고 값을
     PyYAML(allow_unicode=False · 기본 폭 80)이 쓰는 꼴('"\\uD55C\\uAE00 …/<이름>"')로 바꾼다. 폴더 이름이 길어 값이 80 칸을 넘는다 —
     PyYAML 은 그 값을 '\\' 이어짐이나 공백 자리에서 둘째 줄로 접는다(2026-12-04 · 예전엔 width=4096 으로 써 접힘을 가렸다 — 접힌 값은
     읽는 쪽이 첫 줄만 읽어 경로가 깨졌다. 이제 논리 줄 앞단 YamlLogicalLines.h 가 잇는다).
     입력 경로 값이 없는 op(generate box · battery)은 output 을 '한글 dir/<이름>' 으로 바꾼다.
  ② rc 0 · help 사례의 산출이 (그 자리 또는 '한글 dir/' 에) 새로 생겼는가 · 역슬래시 · 따옴표가 든 이름의 파일이 없는가.
  map 은 help 사례가 YAML 을 쓰지 않아 같은 덱으로 map YAML(bent · flat)을 쓴다.
  squeeze · generate-var 는 YAML 에 경로 값이 없어, 수 값을 ASCII 이스케이프('"-0\\u002E01"' · '"1\\u00300.0"')로 쓴 산출이 이스케이프
  없이 쓴 산출과 바이트로 같은지 본다.

usage: test_yaml_escaped_values.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True

KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KR, "tools", "help"))
from ops_help import OPS  # noqa: E402

try:
    import yaml  # PyYAML — 있으면 쓰기 꼴을 PyYAML 에서 그대로 받는다
except ImportError:  # -I 로 못 읽으면 손으로 같은 꼴을 만든다
    yaml = None

FAILS = []
# ★폴더 이름이 길어 PyYAML 기본 폭(80)에서 값이 정말 접힌다(2026-12-04 · 리뷰 — 예전엔 width=4096 으로 써 접힘을 가렸다).
#   한글 한 글자가 \uXXXX 여섯 칸이라 'key: "\uD55C…' 가 80 칸을 넘어 PyYAML 이 '\' 이어짐이나 공백 자리에서 둘째 줄로 접는다
NONASCII_DIR = "한글 폴더 이름이 꽤 긴 경우의 dir"
# 값을 바꾼 op — 공통 규칙으로 옮긴 읽기(2026-12-03). 경로 값이 있는 help 사례를 돈다
PATH_OPS = (
    # StandaloneYamlBase::stripQuotes 를 쓰는 열일곱
    "wrap", "update", "restack", "bend", "indent", "formstrain", "convert", "refine", "elform", "disconnect", "iga",
    "warpage", "offset", "id_floor", "rebind_entities_after_remesh", "cad_solid_merge_to_deck", "apply_carryover_plan",
    # 저마다의 stripQuotes · 안쪽 따옴표 벗기기
    "assemble", "stabilize", "hfdamp", "strip", "relax", "tetremesh", "cclip", "modelmeta", "implicit", "explicit",
    "meshfix", "modal", "merge", "optimize", "load", "boundary", "rbe", "contact", "matswap", "matdb", "ale",
    "cnrb2solid", "cnrb2spring", "database",
    # 입력 경로 값이 없다 — output 을 비 ASCII 폴더로
    "generate", "battery",
)
OUTPUT_ONLY = ("generate", "battery")
KV = re.compile(r"^(\s*(?:-\s+)?([A-Za-z_][\w.\-]*)\s*:\s*)(\S.*)$")
GMSH = os.environ.get("KOOREMAPPER_GMSH") or os.path.join(KR, "dist", "gmsh", "gmsh")
if not os.path.exists(GMSH):
    GMSH = "/home/koopark/claude/KooRemapper/dist/gmsh/gmsh"   # 작업 트리엔 dist/gmsh 가 없다


def check(name, cond, detail=""):
    print("  %-70s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s%s" % (name, ("   " + str(detail).strip()[:300]) if detail else ""))


def kv(lead, key, value):
    """PyYAML(allow_unicode=False · 기본 폭 80)이 'key: value' 한 쌍을 쓰는 꼴 — 비 ASCII 가 들면 큰따옴표 + \\uXXXX, 80 칸을 넘으면
    접는다(이어짐 줄은 키 열보다 깊게). lead 는 키 앞(들여쓰기 · '- '). 돌려주는 것은 줄 목록."""
    if yaml is not None:
        out = yaml.safe_dump({key: value}, allow_unicode=False).rstrip("\n").split("\n")
    else:
        body = ""
        for ch in value:
            o = ord(ch)
            if ch in '"\\':
                body += "\\" + ch
            elif 0x20 <= o < 0x7F:
                body += ch
            elif o <= 0xFFFF:
                body += "\\u%04X" % o
            else:
                body += "\\U%08X" % o
        out = ['%s: "%s"' % (key, body)]
    pad = " " * len(lead)
    return [lead + out[0]] + [pad + l for l in out[1:]]


def env():
    e = dict(os.environ)
    if os.path.exists(GMSH):
        e["KOOREMAPPER_GMSH"] = GMSH
    return e


def run_cmd(binary, cwd, args):
    p = subprocess.run([binary] + args, cwd=cwd, capture_output=True, text=True, timeout=900, env=env(),
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def bad_names(d):
    """이스케이프를 풀지 않으면 생기는 이름 — 역슬래시 · 따옴표가 든 파일 · 폴더."""
    bad = []
    for root, dirs, files in os.walk(d):
        bad += [os.path.join(root, f) for f in dirs + files if "\\" in f or '"' in f]
    return bad


def setup(root, spec):
    tmp = os.path.join(root, spec["name"])
    os.makedirs(tmp)
    for need in spec["needs"]:
        os.makedirs(os.path.dirname(os.path.join(tmp, need)), exist_ok=True)
        shutil.copy(os.path.join(KR, need), os.path.join(tmp, need))
    for fname, content in spec["files"].items():
        with open(os.path.join(tmp, fname), "w", newline="\n", encoding="utf-8") as f:
            f.write(content)
    for c in spec["cmds"][:-1]:
        rc, out = run_cmd(binary_g, tmp, c.split()[1:])
        if rc != 0:
            return tmp, "앞 명령 rc=%d (%s) %s" % (rc, c, out[-200:])
    return tmp, None


def copy_siblings(src_file, dst_dir):
    """입력 파일이 있는 폴더의 파일을 모두 dst_dir 로 — 인클루드 · 짝 파일(같은 폴더)도 따라간다."""
    os.makedirs(dst_dir, exist_ok=True)
    folder = os.path.dirname(src_file)
    for f in os.listdir(folder):
        p = os.path.join(folder, f)
        if os.path.isfile(p) and not os.path.exists(os.path.join(dst_dir, f)):
            shutil.copy(p, os.path.join(dst_dir, f))


def path_case(binary, root, spec):
    name = spec["name"]
    tmp, err = setup(root, spec)
    if err:
        check("%s help 사례 앞 명령" % name, False, err)
        return
    target = [a for a in spec["cmds"][-1].split() if a.endswith((".yaml", ".yml"))][-1]
    ydir = os.path.dirname(os.path.join(tmp, target))
    nad = os.path.join(ydir, NONASCII_DIR)
    lines, changed = [], []
    for ln in open(os.path.join(tmp, target), encoding="utf-8").read().split("\n"):
        m = KV.match(ln)
        v = m.group(3).strip() if m else ""
        key = m.group(2) if m else ""
        src = os.path.join(ydir, v)
        lead = m.group(1)[:m.group(1).index(key)] if m else ""
        if m and name not in OUTPUT_ONLY and key not in ("output", "report") and v and os.path.isfile(src):
            copy_siblings(src, nad)
            nv = NONASCII_DIR + "/" + os.path.basename(v)
            lines += kv(lead, key, nv)
            changed.append(key)
        elif m and name in OUTPUT_ONLY and key == "output":
            os.makedirs(nad, exist_ok=True)
            lines += kv(lead, key, NONASCII_DIR + "/" + v)
            changed.append(key)
        else:
            lines.append(ln)
    with open(os.path.join(tmp, target), "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(lines))
    sample = [l for l in lines if "\\u" in l][:1]
    folded = any(l.rstrip().endswith("\\") or (l.startswith(" ") and "\\u" in l and ":" not in l) for l in lines)
    check("%s 값 %s 을 '\\uD55C\\uAE00 …/…'(폭 80 · 접힘 %s) 로 썼다 %s" % (name, "+".join(changed) or "(없음)",
                                                                       "있음" if folded else "없음", sample[:1]),
          bool(changed) and bool(sample) and (folded or yaml is None))
    t0 = time.time() - 1
    rc, out = run_cmd(binary, tmp, spec["cmds"][-1].split()[1:])
    check("%s 이스케이프 경로 — rc=0" % name, rc == 0,
          [l for l in out.splitlines() if "ERROR" in l][-2:] or out[-300:])
    # 산출 — 그 자리(YAML 기준) 또는 비 ASCII 폴더(모델 옆 · output 을 옮긴 op)에 새로 생겼는가
    missing = []
    for o in spec["outputs"]:
        if name == "generate" and o != "box.k":
            continue   # 앞 명령(generate teardrop)의 산출이다
        here = [os.path.join(tmp, o), os.path.join(nad, os.path.basename(o)),
                os.path.join(ydir, NONASCII_DIR, os.path.basename(o))]
        if not any(os.path.exists(p) and os.path.getmtime(p) >= t0 for p in here):
            missing.append(o)
    check("%s 산출 %s · 역슬래시 · 따옴표 든 이름 없음" % (name, spec["outputs"]),
          not missing and not bad_names(tmp), (missing, bad_names(tmp)))


def map_case(binary, root, spec):
    """map — help 사례는 위치 인자라 같은 덱으로 YAML 모드를 돌린다(bent · flat 을 비 ASCII 폴더로)."""
    tmp, err = setup(root, spec)
    if err:
        check("map help 사례 앞 명령", False, err)
        return
    args = spec["cmds"][-1].split()[2:]          # demo_bent.k demo_flat_fine.k mapped.k
    nad = os.path.join(tmp, NONASCII_DIR)
    copy_siblings(os.path.join(tmp, args[0]), nad)
    with open(os.path.join(tmp, "map.yaml"), "w", newline="\n", encoding="utf-8") as f:
        f.write("\n".join(kv("", "bent", NONASCII_DIR + "/" + args[0]) + kv("", "flat", NONASCII_DIR + "/" + args[1]) +
                          ["output: %s" % args[2]]) + "\n")
    t0 = time.time() - 1
    rc, out = run_cmd(binary, tmp, ["map", "map.yaml"])
    p = os.path.join(tmp, args[2])
    check("map YAML bent · flat 이스케이프 경로 — rc=0 · %s" % args[2],
          rc == 0 and os.path.exists(p) and os.path.getmtime(p) >= t0 and not bad_names(tmp),
          [l for l in out.splitlines() if "ERROR" in l][-2:] or out[-300:])


def body(path):
    """산출의 바이트 — 쓴 시각 줄(「$ Date: … 초까지」)은 뺀다. 두 번 도는 사이 초가 넘어가면 같은 산출이 달라 보였다(2026-12-26)."""
    with open(path, "rb") as f:
        return re.sub(rb"^\$ Date: [^\r\n]*", b"", f.read(), flags=re.M)


def same_output_case(binary, root, spec, edits, outputs):
    """경로 값이 없는 op — 값 하나를 ASCII 이스케이프로 쓴 산출이 그대로 쓴 산출과 같은가."""
    name = spec["name"]
    tmp, err = setup(root, spec)
    if err:
        check("%s help 사례 앞 명령" % name, False, err)
        return
    target = [a for a in spec["cmds"][-1].split() if a.endswith((".yaml", ".yml"))][-1]
    args = spec["cmds"][-1].split()[1:]
    rc0, out0 = run_cmd(binary, tmp, args)
    base = {o: body(os.path.join(tmp, o)) for o in outputs if os.path.exists(os.path.join(tmp, o))}
    text = spec["files"][target]
    for old, new in edits:
        assert old in text, (name, old)
        text = text.replace(old, new)
    for o in outputs:
        if os.path.exists(os.path.join(tmp, o)):
            os.remove(os.path.join(tmp, o))
    with open(os.path.join(tmp, target), "w", newline="\n", encoding="utf-8") as f:
        f.write(text)
    rc, out = run_cmd(binary, tmp, args)
    now = {o: body(os.path.join(tmp, o)) for o in outputs if os.path.exists(os.path.join(tmp, o))}
    check("%s 이스케이프 값 %s — rc=0 · 산출이 이스케이프 없이 쓴 것과 같다" % (name, [n for _o, n in edits]),
          rc0 == 0 and rc == 0 and len(base) == len(outputs) and now == base,
          (rc0, rc, sorted(base), sorted(now), [l for l in out.splitlines() if "ERROR" in l][-2:]))


binary_g = None


def main():
    global binary_g
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    if not os.path.exists(binary):
        print("binary not found")
        return 2
    binary_g = binary      # 앞 명령(generate 등)도 같은 바이너리로
    print("[PyYAML 쓰기 꼴: %s]" % ("yaml.safe_dump" if yaml is not None else "손으로 만든 \\u 이스케이프"))
    specs = {sp["name"]: sp for sp in OPS}
    root = tempfile.mkdtemp(prefix="yesc_")
    try:
        print("[경로 값 — 바꾼 op 의 help 사례]")
        for name in PATH_OPS:
            path_case(binary, os.path.join(root, "p"), specs[name])
        print("[map — YAML 모드]")
        map_case(binary, os.path.join(root, "m"), specs["map"])
        print("[경로 값이 없는 op — ASCII 이스케이프 산출이 같은가]")
        same_output_case(binary, os.path.join(root, "s"), specs["squeeze"],
                         [("eps_x: -0.01", 'eps_x: "-0\\u002E01"'), ("nu: 0.3", "nu: '0.3'")],
                         ["box_sq.k", "box_sq.dynain"])
        same_output_case(binary, os.path.join(root, "s"), specs["generate-var"],
                         [("length_i: 100.0", 'length_i: "1\\u00300.0"')], ["var.k"])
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
