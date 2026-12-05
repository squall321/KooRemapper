#!/usr/bin/env python3
# YAML 의 탭 — 따옴표 안 · 블록 글 몸 · 주석 안이 아닌 탭은 자리가 어디든 rc 1 인지 보는 회귀 시험(δ8a · 사용자 결정 G6 · 2026-12-05)
"""YAML 탭 한 규칙(사용자 결정 2026-12-05 G6 (가) — 「따옴표 안 · 블록 글 몸 · 주석 안이 아닌 탭은 자리가 어디든 rc 1 — PyYAML 과 같은 한 규칙」).

왜 이 시험이 있나.

  들여쓰기 · 목록 대시 뒤 · 쌍점 뒤 · 값 뒤 탭은 이미 rc 1 이었지만, 키 안(`target<TAB>pid`) · 키와 쌍점 사이(`target_pid<TAB>:`) · 따옴표 없는 값 안
  (`note: a<TAB>b`) · 흐름 꼴 안(`[1,<TAB>2]` · `{a:<TAB>1}`) · 탭만 든 빈 줄 · 여러 줄 평문 값의 이음 줄 안은 rc 0 으로 지나갔다(PyYAML 은 모두
  거절 — 같은 YAML 을 두 읽기가 다르게 읽었다). 기대 판정은 PyYAML(`safe_load`)으로 잰 값을 적어 두었다($S/d8a/tab/mk.py 50 사례 표).

무엇을 보나(덱 — 파트 둘 · elform 2).
  Y-1 ★결정이 새로 막는 자리 열둘 — rc 1 · 글 「따옴표 · 블록 글 · 주석 밖에 탭이 있다」 · 산출 없음
  Y-2 이미 막던 자리(들여쓰기 · 대시 뒤 · 쌍점 뒤 · 값 뒤)는 예전 글 그대로
  Y-3 받는 자리(따옴표 안 · 따옴표 키 안 · 주석 안 · 블록 글 | > 몸) — rc 0
  Y-4 큰따옴표 안 탭의 경로 키(output)는 적힌 「제어 문자」 규칙으로 rc 1(PyYAML 은 받는다 — 그대로)
  시작 판(3c451cd4)에서 빨강 — Y-1 의 열둘.

usage: test_yaml_tab_rule.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
T = "\t"
HEAD = "base_model: m.k\noutput: o\n"
OPS = "operations:\n  - type: elform\n    target_elform: 2\n"
NEW_MSG = "따옴표 · 블록 글 · 주석 밖에 탭이 있다"


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def cfg(top="", opl=""):
    return HEAD + top + OPS + opl


def deck():
    pts = [(x, y, z) for z in (0.0, 1.0) for y in (0.0, 1.0) for x in (0.0, 1.0, 2.0)]
    L = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(pts)]
    L += ["*PART", "a", "%10d%10d%10d" % (1, 1, 1), "*PART", "b", "%10d%10d%10d" % (2, 2, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (2, 1),
          "*MAT_ELASTIC", "%10d%10.2e%10.1f%10.2f" % (1, 7.8e-9, 210000.0, 0.3),
          "*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in (1, 2, 5, 4, 7, 8, 11, 10)),
          "%8d%8d" % (2, 2) + "".join("%8d" % v for v in (2, 3, 6, 5, 8, 9, 12, 11)), "*END", ""]
    return "\n".join(L)


# (이름, YAML) — PyYAML safe_load 이 거절하는데 시작 판이 rc 0 이던 자리
NEW = [
    ("key_inner", cfg(opl="    target" + T + "pid: 1\n")),
    ("key_colon", cfg(opl="    target_pid" + T + ": 1\n")),
    ("key_colon_sp", cfg(opl="    target_pid " + T + ": 1\n")),
    ("key_colon_top", cfg(top="note" + T + ": x\n")),
    ("key_colon_noval", HEAD + "operations" + T + ":\n  - type: elform\n    target_elform: 2\n"),
    ("val_inner_text", cfg(top="note: a" + T + "b\n")),
    ("blank_tab", cfg(opl=T + "\n")),
    ("blank_sp_tab", cfg(opl="    " + T + "\n")),
    ("flow_seq", cfg(opl="    target_pids: [1," + T + "2]\n")),
    ("flow_map_colon", cfg(top="note: {a:" + T + "1}\n")),
    ("flow_map_key", cfg(top="note: {a" + T + ": 1}\n")),
    ("multi_plain", cfg(top="note: a\n  b" + T + "c\n")),
]
OLD = [  # 이미 막던 자리 — 예전 글
    ("indent", cfg(opl="  " + T + "target_pid: 1\n"), "YAML 들여쓰기에 탭을 쓸 수 없습니다"),
    ("dash_after", HEAD + "operations:\n  -" + T + "type: elform\n    target_elform: 2\n", "목록 대시 '-' 뒤에 탭이 있다"),
    ("colon_after", cfg(opl="    target_pid:" + T + "1\n"), "쌍점 ':' 뒤에 탭이 있다"),
    ("val_after", cfg(opl="    target_pid: 1" + T + "\n"), "값 뒤에 탭이 있다"),
]
OK = [  # PyYAML 도 받는 자리
    ("dq_inner", cfg(top="note: \"a" + T + "b\"\n")),
    ("sq_inner", cfg(top="note: 'a" + T + "b'\n")),
    ("dq_key_inner", cfg(top="\"no" + T + "te\": x\n")),
    ("cmt_inner", cfg(opl="    target_pid: 1 # a" + T + "b\n")),
    ("cmt_line_inner", cfg(opl="    # a" + T + "b\n")),
    ("block_lit", cfg(top="note: |\n  a" + T + "b\n")),
    ("block_fold", cfg(top="note: >\n  a" + T + "b\n")),
    ("block_lit_lead", cfg(top="note: |\n  " + T + "a\n")),
]


def run(binary, root, name, text):
    d = os.path.join(root, name)
    os.makedirs(d)
    with open(os.path.join(d, "m.k"), "w", newline="\n") as f:
        f.write(deck())
    with open(os.path.join(d, "c.yaml"), "w", newline="\n") as f:
        f.write(text)
    p = subprocess.run([binary, "assemble", "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr, os.path.exists(os.path.join(d, "o.k"))


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="yaml_tab_rule_")
    try:
        for name, text in NEW:
            rc, out, wrote = run(binary, root, "n_" + name, text)
            check("Y-1 ★%s — rc 1 · 새 글 · 산출 없음" % name, rc == 1 and NEW_MSG in out and not wrote, (rc, out[-300:]))
        for name, text, msg in OLD:
            rc, out, wrote = run(binary, root, "o_" + name, text)
            check("Y-2 %s — rc 1 · 예전 글 「%s」" % (name, msg), rc == 1 and msg in out and not wrote, (rc, out[-300:]))
        for name, text in OK:
            rc, out, wrote = run(binary, root, "k_" + name, text)
            check("Y-3 %s — rc 0" % name, rc == 0 and wrote, (rc, out[-300:]))
        rc, out, wrote = run(binary, root, "dq_path", "base_model: m.k\noutput: \"o" + T + "x\"\n" + OPS)
        check("Y-4 큰따옴표 안 탭의 경로 키 — 제어 문자 규칙으로 rc 1", rc == 1 and "제어 문자" in out and not wrote, (rc, out[-300:]))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:500])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
