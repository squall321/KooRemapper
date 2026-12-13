#!/usr/bin/env python3
# 큰따옴표 YAML 값의 역슬래시 회귀 시험 — 모르는 이스케이프는 그대로 · 풀린 제어 문자가 경로 · 제목에 들면 rc 1
"""큰따옴표 값의 역슬래시(2026-12-04 · 사용자 결정 「모르는 이스케이프는 그대로 + 제어 문자는 거절」).

왜 이 시험이 있나.

  큰따옴표 값은 YAML 이스케이프로 푼다(util/YamlComment.h 의 yamlDecodeQuotedScalar). 예전엔 YAML 이 정하지 않은 이스케이프(\\d · 16진이
  모자란 \\U)의 역슬래시를 떼어 "C:\\Users\\x" 가 'C:Usersx' 가 됐고, 정한 이스케이프 \\n · \\t 가 Windows 경로 안에서 풀려
  "res\\dir\\new.k" 는 줄바꿈이 든 파일 이름으로, part_title: "PLATE\\n*END" 는 *PART 제목 줄 뒤에 '*END' 키워드 줄을 덱에 심었다(rc 0).
  이제 모르는 이스케이프는 역슬래시째 두고, 푼 값에 제어 문자(줄바꿈 · 탭 · CR · 그 밖의 C0 · DEL)가 있는데 그 값이 파일 이름 · 경로 ·
  카드 글(제목 · 키워드)로 쓰이는 키면 앞단(YamlLogicalLines.h)이 rc 1 로 멈춘다 — 글 끝은 「Windows 경로는 작은따옴표로」.

무엇을 보나 — 덱은 generate box(help 사례 box.yaml).
  B-1 model: "C:\\Users\\x.k"(작업 폴더에 그 글자 그대로의 이름으로 둔 덱 · \\U 는 16진 8자리가 아니고 \\x 는 2자리가 아니다) —
      역슬래시째 읽어 rc 0(\\b · \\t · \\n 처럼 YAML 이 정한 글자 뒤면 풀린다 — 그래서 작은따옴표로)
  B-2 model: "in\\dir.k"(\\d 는 YAML 이스케이프가 아니다) — 역슬래시째 읽어 rc 0
  B-3 output: "res\\dir\\new.k"(\\n 이 든다) — rc 1 · 글 끝 「Windows 경로는 작은따옴표로」 · 아무 파일도 쓰지 않는다(relax · assemble)
  B-4 part_title: "PLATE\\n*END"(offset 단독 · assemble) · title 의 \\t — rc 1 · 같은 글 끝 · 쓰지 않는다
  B-5 output: 'res\\dir\\new.k'(작은따옴표) — 이스케이프가 없어 그 이름 그대로 rc 0
  B-6 output: "\\uACB0\\uACFC.k"(PyYAML 이 쓰는 한글) — 예전처럼 풀어 '결과.k'
  B-7 notes: "a\\nb"(모르는 키 · 경로 아님) — 막지 않는다(경고만)

usage: test_yaml_backslash_values.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

KR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(KR, "tools", "help"))
from ops_help import OPS  # noqa: E402

FAILS = []
SPECS = {o["name"]: o for o in OPS}
BOX_YAML = SPECS["relax"]["files"]["box.yaml"]
HINT = "Windows 경로는 작은따옴표로"
OFFSET_BODY = ("base_model: box.k\noutput: box_offset\noperations:\n  - type: offset\n    source_pid: 1\n"
               "    element_type: solid\n    thickness: 1.0\n    num_layers: 2\n    offset_direction: +z\n"
               "    connection_mode: tied\n    new_pid: 10\n    part_title: %s\n"
               "    material_card: |\n      *MAT_ELASTIC\n      $#     mid        ro         e        pr\n"
               "           @MID@  7.85E-09  2.10E+05       0.3\n")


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


def last_error(out):
    errs = [l for l in out.splitlines() if "ERROR" in l]
    return errs[-1] if errs else ""


def relax_yaml(model, output):
    return "model: %s\noutput: %s\nlevel: 2\nmode: explicit\ndrterm: 100.0\nendtime: 1.0\n" % (model, output)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="ybs_")
    try:
        print("[B-1 · B-2 모르는 이스케이프는 역슬래시째]")
        d = box_dir(binary, root, "b1")
        shutil.copy(os.path.join(d, "box.k"), os.path.join(d, "C:\\Users\\x.k"))
        write(d, "r.yaml", relax_yaml('"C:\\Users\\x.k"', "r1.k"))
        rc, out = run(binary, d, ["relax", "r.yaml"])
        check('model: "C:\\Users\\x.k" — 그 이름의 덱을 읽어 rc 0', rc == 0 and os.path.exists(os.path.join(d, "r1.k")),
              (rc, last_error(out)))
        shutil.copy(os.path.join(d, "box.k"), os.path.join(d, "in\\dir.k"))
        write(d, "r2.yaml", relax_yaml('"in\\dir.k"', "r2.k"))
        rc, out = run(binary, d, ["relax", "r2.yaml"])
        check('model: "in\\dir.k" — \\d 를 역슬래시째 읽어 rc 0', rc == 0 and os.path.exists(os.path.join(d, "r2.k")),
              (rc, last_error(out)))

        print("[B-3 경로에 풀린 줄바꿈 — rc 1]")
        d = box_dir(binary, root, "b3")
        before = set(os.listdir(d))
        write(d, "r.yaml", relax_yaml("box.k", '"res\\dir\\new.k"'))
        rc, out = run(binary, d, ["relax", "r.yaml"])
        made = set(os.listdir(d)) - before - {"r.yaml"}
        check('relax output: "res\\dir\\new.k" — rc 1 · 글 끝 「%s」 · 쓰지 않았다' % HINT,
              rc == 1 and last_error(out).rstrip().endswith(HINT) and not made, (rc, last_error(out), made))
        write(d, "a.yaml", 'base_model: box.k\noutput: "res\\dir\\new"\noperations:\n  - type: elform\n    target_elform: 2\n')
        rc, out = run(binary, d, ["assemble", "a.yaml"])
        made = set(os.listdir(d)) - before - {"r.yaml", "a.yaml"}
        check('assemble output: "res\\dir\\new" — rc 1 · 글 끝 「%s」 · 쓰지 않았다' % HINT,
              rc == 1 and last_error(out).rstrip().endswith(HINT) and not made, (rc, last_error(out), made))

        print("[B-4 제목에 풀린 제어 문자 — rc 1]")
        for op, title in (("offset", '"PLATE\\n*END"'), ("assemble", '"PLATE\\n*END"'), ("offset", '"A\\tB"')):
            d = box_dir(binary, root, "b4_%s_%d" % (op, len(os.listdir(root))))
            write(d, "o.yaml", OFFSET_BODY % title)
            rc, out = run(binary, d, [op, "o.yaml"])
            check("%s part_title: %s — rc 1 · 글 끝 「%s」 · 쓰지 않았다" % (op, title, HINT),
                  rc == 1 and last_error(out).rstrip().endswith(HINT) and not os.path.exists(os.path.join(d, "box_offset.k")),
                  (rc, last_error(out)))

        print("[B-5 작은따옴표는 이스케이프가 없다]")
        d = box_dir(binary, root, "b5")
        write(d, "r.yaml", relax_yaml("box.k", "'res\\dir\\new.k'"))
        rc, out = run(binary, d, ["relax", "r.yaml"])
        check("relax output: 'res\\dir\\new.k' — 그 이름 그대로 rc 0", rc == 0 and os.path.exists(os.path.join(d, "res\\dir\\new.k")),
              (rc, last_error(out), sorted(os.listdir(d))))

        print("[B-6 \\uXXXX 한글은 그대로 푼다]")
        d = box_dir(binary, root, "b6")
        write(d, "r.yaml", relax_yaml("box.k", '"\\uACB0\\uACFC.k"'))
        rc, out = run(binary, d, ["relax", "r.yaml"])
        check('relax output: "\\uACB0\\uACFC.k" — 결과.k · rc 0', rc == 0 and os.path.exists(os.path.join(d, "결과.k")),
              (rc, last_error(out)))

        print("[B-7 경로 · 제목이 아닌 키의 제어 문자는 막지 않는다]")
        d = box_dir(binary, root, "b7")
        write(d, "r.yaml", relax_yaml("box.k", "r7.k") + 'notes: "a\\nb"\n')
        rc, out = run(binary, d, ["relax", "r.yaml"])
        check('notes: "a\\nb" — rc 0(모르는 키 경고만)', rc == 0 and os.path.exists(os.path.join(d, "r7.k")),
              (rc, last_error(out)))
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
