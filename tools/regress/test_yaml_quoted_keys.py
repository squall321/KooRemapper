#!/usr/bin/env python3
# 설정 키를 따옴표로 감싸도 맨 키와 같은 산출인지 op 마다 재는 회귀 시험 — 블록 키 · 흐름 매핑 · 카드 블록
"""**따옴표로 감싼 설정 키** (2026-12-26).

왜 이 시험이 있나 — YAML 에서 `"model": box.k` 와 `model: box.k` 는 같은 말이고, JSON 을 그대로 붙여 넣은 설정이 앞의 꼴이다. 리더들은 따옴표째 견줘 모르는 키로 보고 값을
버렸다 — 맨 위 키면 [WARN] 뒤 rc 1, 목록 항목의 키면 [WARN] 뒤 기본값, 흐름 매핑(`{ "pid": 1 }`) 안이면 그 말조차 없었다.

무엇을 보나.
  Q-1 ★도움말 사례마다 블록 키를 모두 따옴표로 감싼 설정 — 종료 코드 · 산출이 맨 키와 같고 「모르는 키」 가 없다
  Q-2 ★흐름 매핑 — `{ "pid": 1 }` · JSON 꼴 `{"pid":1}` · 작은따옴표 · 여러 줄에 나눈 것이 단독 · assemble 에서 맨 키와 같다
  Q-3 ★카드 블록을 여는 키(`"material_card": |`) — 카드 글은 그대로다
  Q-4 값은 건드리지 않는다 — 따옴표 · 쌍점이 든 제목이 그대로 산출에 있다
  Q-5 맨 키로 적을 수 없는 글자가 든 키는 따옴표째 모르는 키다 — [WARN] 한 줄

usage: test_yaml_quoted_keys.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

sys.dont_write_bytecode = True
REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "help"))
from ops_help import OPS  # noqa: E402

FAILS, N = [], [0]
SPECS = {o["name"]: o for o in OPS}
# 설정 YAML 을 읽는 op(`test_yaml_unknown_keys.py` 의 목록) — meshfix · tetremesh 처럼 오래 걸리는 재메시는 뺀다
COVERED = ("generate", "generate-var", "battery", "cclip", "convert", "refine", "elform", "disconnect", "offset", "wrap", "restack", "update", "iga", "cnrb2solid", "merge",
           "strip", "squeeze", "formstrain", "warpage", "bend", "indent", "matdb", "matswap", "assemble", "load", "boundary", "rbe", "cnrb2spring", "contact", "relax",
           "stabilize", "database", "hfdamp", "implicit", "explicit", "modal", "ale", "optimize", "modelmeta")
KEY = re.compile(r"^(\s*(?:-\s+)*)([A-Za-z_][\w.\-]*)(\s*:)(?=\s|$)")


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-600:]))


def quoted(text):
    """블록 키를 모두 따옴표로 — 큰따옴표와 작은따옴표를 번갈아. 카드 블록(`키: |`) 안의 줄은 글이라 그대로 둔다"""
    out, inside, n = [], None, 0
    for l in text.split("\n"):
        ind = len(l) - len(l.lstrip(" "))
        if inside is not None:
            if not l.strip() or ind > inside:
                out.append(l)
                continue
            inside = None
        m = KEY.match(l)
        if m:
            q = "\"'"[n % 2]
            n += 1
            if re.search(r":\s*[|>][-+0-9]*\s*(#.*)?$", l):
                inside = len(m.group(1))
            l = m.group(1) + q + m.group(2) + q + l[m.end(2):]
        out.append(l)
    return "\n".join(out), n


def snapshot(d, skip):
    out = {}
    for base, _, names in os.walk(d):
        for f in names:
            p = os.path.join(base, f)
            if os.path.relpath(p, d) not in skip:
                out[os.path.relpath(p, d)] = re.sub(rb"\$ Date: [^\r\n]*", b"", open(p, "rb").read())   # 머리의 날짜는 초마다 다르다
    return out


def run_spec(binary, spec, edit):
    """도움말 사례를 새 폴더에서 돈다 → (rc, 산출들, 화면). edit 가 마지막 명령의 설정 글을 고친다"""
    d = tempfile.mkdtemp(prefix="yqk_")
    try:
        for need in spec["needs"]:
            os.makedirs(os.path.dirname(os.path.join(d, need)), exist_ok=True)
            shutil.copy(os.path.join(REPO, need), os.path.join(d, need))
        for f, t in spec["files"].items():
            open(os.path.join(d, f), "w", encoding="utf-8").write(t)
        for c in spec["cmds"][:-1]:
            subprocess.run([binary] + c.split()[1:], cwd=d, capture_output=True, timeout=600)
        target = [a for a in spec["cmds"][-1].split() if a.endswith((".yaml", ".yml"))][-1]
        p = os.path.join(d, target)
        text, n = edit(open(p, encoding="utf-8").read())
        open(p, "w", encoding="utf-8").write(text)
        r = subprocess.run([binary] + spec["cmds"][-1].split()[1:], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
        return r.returncode, snapshot(d, {target}), r.stdout + r.stderr, n
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])

    def both(name):
        return run_spec(b, SPECS[name], lambda t: (t, 0)), run_spec(b, SPECS[name], quoted)
    with ThreadPoolExecutor(4) as pool:
        for name, (plain, q) in zip(COVERED, pool.map(both, COVERED)):
            check("Q-1 ★%s — 키 %d 개를 따옴표로 감싸도 같은 산출" % (name, q[3]), plain[0] == q[0] == 0 and q[3] > 1 and plain[1] == q[1] and "모르는 키" not in q[2],
                  (plain[0], q[0], sorted(k for k in set(plain[1]) | set(q[1]) if plain[1].get(k) != q[1].get(k)), [l for l in q[2].splitlines() if "모르는 키" in l or "[ERROR]" in l][:3]))

    d = tempfile.mkdtemp(prefix="yqk2_")
    deck = open(os.path.join(REPO, "examples", "disconnect", "two_hex_2part.k"), encoding="utf-8").read()
    try:
        def run(cmd, text):
            for f in os.listdir(d):
                os.remove(os.path.join(d, f))
            for n, t in (("m.k", deck), ("c.yaml", text)):
                open(os.path.join(d, n), "w", encoding="utf-8").write(t)
            r = subprocess.run([b, cmd, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
            return r.returncode, snapshot(d, {"m.k", "c.yaml"}), r.stdout + r.stderr

        one = "model: m.k\noutput: o.k\ncontacts:\n  - action: create\n    type: automatic_surface_to_surface\n    slave: %s\n    master: %s\n"
        asm = "base_model: m.k\noutput: o.k\noperations:\n  - type: contact\n    contacts:\n      - action: create\n        type: automatic_surface_to_surface\n        slave: %s\n        master: %s\n"
        forms = {"큰따옴표": ('{ "pid": 1, "as_segment": true }', '{ "pids": [2], "as_segment": true }'), "JSON 꼴": ('{"pid":1,"as_segment":true}', '{"pids":[2],"as_segment":true}'),
                 "작은따옴표": ("{ 'pid': 1, 'as_segment': true }", "{ 'pids': [2], 'as_segment': true }"),
                 "여러 줄": ('{\n            "pid": 1,\n            "as_segment": true }', '{ "pids": [\n            2],\n            "as_segment": true }')}
        for cmd, y in (("contact", one), ("assemble", asm)):
            plain = run(cmd, y % ("{ pid: 1, as_segment: true }", "{ pids: [2], as_segment: true }"))
            check("Q-2 %s — 맨 키의 흐름 매핑이 돈다" % cmd, plain[0] == 0 and b"*CONTACT_AUTOMATIC" in b"".join(plain[1].values()), plain[2][-300:])
            for how, pair in forms.items():
                q = run(cmd, y % pair)
                check("Q-2 ★%s — 흐름 매핑의 %s 키 = 맨 키" % (cmd, how), q[0] == 0 and q[1] == plain[1] and "모르는 키" not in q[2], (q[0], [l for l in q[2].splitlines() if "[ERROR]" in l or "[WARN]" in l][:3]))

        card = "    material_card: |\n      *MAT_ELASTIC\n      $# \"mid\": 1\n           @MID@   1.0E-9    1000.0       0.3\n"
        off = "base_model: m.k\noutput: o.k\noperations:\n  - type: offset\n    source_pid: 2\n    thickness: 0.5\n    offset_direction: +z\n" + card
        plain, q = run("assemble", off), run("assemble", off.replace("material_card:", '"material_card":'))
        check("Q-3 ★\"material_card\": | — 맨 키와 같은 산출 · 카드의 주석 글도 그대로", plain[0] == q[0] == 0 and plain[1] == q[1] and "모르는 키" not in q[2], (plain[0], q[0], plain[2][-200:], q[2][-300:]))
        box = "output: o.k\nlx: 1.0\nly: 1.0\nlz: 1.0\nnx: 1\nny: 1\nnz: 1\npart_title: '\"pid\": 1, {\"a\":2}'\n"
        open(os.path.join(d, "b.yaml"), "w", encoding="utf-8").write(box)
        r = subprocess.run([b, "generate", "box", "b.yaml"], cwd=d, capture_output=True, text=True, timeout=300)
        check("Q-4 따옴표와 쌍점이 든 값(part_title)은 그대로다", r.returncode == 0 and '"pid": 1, {"a":2}\n' in open(os.path.join(d, "o.k"), encoding="utf-8").read(), r.stdout[-300:])
        q = run("relax", "model: m.k\noutput: o.k\n\"my level\": 2\n")
        check("Q-5 빈칸이 든 키는 모르는 키다 — [WARN] 한 줄 · rc 0", q[0] == 0 and [l.count('"my level"') for l in q[2].splitlines() if "모르는 키" in l] == [1], (q[0], q[2][-400:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d — %d 항" % (len(FAILS), N[0]))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % N[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
