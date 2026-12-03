#!/usr/bin/env python3
# JSON 입력(대응표 · range_diff · 재질 DB) 맨 앞에 UTF-8 BOM 이 붙어도 BOM 없는 쌍둥이와 같은 rc · 산출 · 화면(+경고 한 줄)인지 보는 회귀 시험
"""JSON 입력 맨 앞의 UTF-8 BOM (2026-12-03 · B12 — 미룬 결함 3차 1판 5-2 「재기만」 의 줄).

왜 이 시험이 있나.

  윈도우 메모장은 저장할 때 맨 앞에 BOM(EF BB BF)을 붙인다. 덱 · 번들 · 조각 · 격자 · 설정 YAML 은 11-21 에 떼고 읽게 했지만
  JSON 입력은 재기만 했다 — 실측(11-21 · 설치된 판) 모두 rc 1 이고 까닭 글이 BOM 을 말하지 않았다.
    · 대응표(id_floor · cad_solid_merge_to_deck 의 fragment_map) — 「대응표 JSON 문법 — 0째 바이트: 값이 아니다」
    · rebind_entities_after_remesh 의 range_diff — 「range_diff JSON — 0째 바이트: 값이 아니다」
    · matdb 의 재질 DB — 「Cannot load database from: …」
  이제 이 넷은 BOM 을 떼고 읽고 파일 이름을 대는 경고 한 줄을 낸다(공용 `json::stripBom` · `json::bomWarning`).
  ⚠ apply_carryover_plan 의 계획(plan.json)은 바꾸지 않았다 — BOM 이면 거절 그대로다(정하지 않았다). 그것도 여기서 못 박는다.
  apply_carryover_plan 의 **조각**(.k)은 2026-12-03(D15 사용자 결정 「떼고 경고로 받는다」)부터 같은 꼴이다 — 예전엔 rc 1.

무엇을 보나(도움말 사례를 판으로 쓴다).
  op 마다 JSON 입력에 BOM 을 붙여 돌린다 → rc 0 · rc 가 쌍둥이와 같다 · 산출 파일이 쌍둥이와 바이트로 같다(날짜 · 시각 줄은 가린다) ·
  화면에 그 파일 이름을 대는 「UTF-8 BOM」 경고가 딱 한 줄 · 그 줄을 빼면 화면도 같다(시각 · 걸린 시간은 가린다).
  apply_carryover_plan — 계획에 BOM → rc 1 · 덱을 쓰지 않는다 · 「BOM 을 떼고 읽었다」 경고가 없다. 조각에 BOM → rc 0 · 산출 덱이
  쌍둥이와 같다 · 조각 이름을 대는 경고 한 줄 · 그 줄을 빼면 화면이 같다.

usage: test_json_bom.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools", "help"))
from ops_help import OPS  # noqa: E402

BOM = b"\xef\xbb\xbf"
DATE = re.compile(rb"\d{4}[-/]\d{2}[-/]\d{2}|\d{2}:\d{2}:\d{2}")
CLOCK = re.compile(r"\[\d{4}-\d{2}-\d{2} [\d:.]+\]|\d+(\.\d+)?\s*(ms|s|초)\b|\d{4}[-/]\d{2}[-/]\d{2}|\d{2}:\d{2}:\d{2}")
FAILS, OKS = [], []

# op → BOM 을 붙일 JSON 입력(사례 폴더 기준)
CASES = [
    ("id_floor", "examples/cad_solid_merge_to_deck/stepforge_fragment.json"),
    ("cad_solid_merge_to_deck", "examples/cad_solid_merge_to_deck/stepforge_fragment.json"),
    ("rebind_entities_after_remesh", "examples/rebind_entities_after_remesh/range_diff.json"),
    ("matdb", "materials/material_db.json"),
]


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def call(binary, cwd, cmd, timeout=900):
    p = subprocess.run([binary] + cmd.split()[1:], cwd=cwd, capture_output=True, timeout=timeout)
    return p.returncode, (p.stdout + p.stderr).decode("utf-8", "replace")


def snapshot(d):
    snap = {}
    for dp, _dirs, names in os.walk(d):
        for n in names:
            p = os.path.join(dp, n)
            with open(p, "rb") as f:
                snap[os.path.relpath(p, d)] = f.read()
    return snap


def prepare(binary, top, spec):
    """사례 폴더를 차리고 제 명령 앞까지 돌린다 → (폴더, 제 명령)."""
    base = os.path.join(top, spec["name"])
    os.makedirs(base)
    for need in spec["needs"]:
        shutil.copytree(os.path.dirname(os.path.join(REPO, need)), os.path.join(base, os.path.dirname(need)), dirs_exist_ok=True)
    for fname, content in spec["files"].items():
        with open(os.path.join(base, fname), "w", encoding="utf-8") as f:
            f.write(content)
    own = [i for i, c in enumerate(spec["cmds"]) if c.split()[1] == spec["name"]]
    for c in spec["cmds"][:own[-1]]:
        rc, text = call(binary, base, c)
        if rc != 0:
            raise RuntimeError("준비 명령 실패 %s: %s" % (c, text[-400:]))
    return base, spec["cmds"][own[-1]]


def go(binary, base, cmd, bom_rel=None):
    """base 를 사본으로 떠 bom_rel 맨 앞에 BOM 을 붙이고 제 명령을 돈다 → (rc, 화면, 바뀐 파일 {이름: 바이트})."""
    run = base + ("_bom" if bom_rel else "_plain")
    shutil.rmtree(run, ignore_errors=True)
    shutil.copytree(base, run)
    if bom_rel:
        p = os.path.join(run, bom_rel)
        with open(p, "rb") as f:
            data = f.read()
        assert not data.startswith(BOM)
        with open(p, "wb") as f:
            f.write(BOM + data)
    before = snapshot(run)
    rc, text = call(binary, run, cmd)
    outs = {r: DATE.sub(b"<D>", d) for r, d in snapshot(run).items() if before.get(r) != d}
    return rc, text, outs


def screen(text):
    return [CLOCK.sub("<T>", l) for l in text.splitlines()]


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    specs = {s["name"]: s for s in OPS}
    top = tempfile.mkdtemp(prefix="kr_json_bom_")
    try:
        for name, rel in CASES:
            base, cmd = prepare(binary, top, specs[name])
            p_rc, p_text, p_outs = go(binary, base, cmd)
            if not check("%s · BOM 없는 쌍둥이 rc 0 · 산출이 있다" % name, p_rc == 0 and p_outs, (p_rc, p_text[-300:])):
                continue
            rc, text, outs = go(binary, base, cmd, rel)
            check("★%s · %s 에 BOM → rc 0(예전엔 rc 1 · 까닭 글이 BOM 을 말하지 않았다)" % (name, os.path.basename(rel)),
                  rc == 0, (rc, [l for l in text.splitlines() if "ERROR" in l][:3] or text[-300:]))
            same = sorted(r for r in set(p_outs) | set(outs) if p_outs.get(r) != outs.get(r))
            check("%s · 산출이 쌍둥이와 바이트로 같다 · 산출에 BOM 없음" % name,
                  not same and not any(BOM in d for d in outs.values()), same)
            warn = [l for l in text.splitlines() if "UTF-8 BOM" in l]
            check("%s · 「UTF-8 BOM」 경고가 딱 한 줄 · 그 파일 이름을 댄다" % name,
                  len(warn) == 1 and rel in warn[0] and "[WARN]" in warn[0], warn or text[-300:])
            rest = screen("\n".join(l for l in text.splitlines() if "UTF-8 BOM" not in l))
            diff = [(a, b) for a, b in zip(screen(p_text), rest) if a != b]
            check("%s · 경고 줄을 빼면 화면이 쌍둥이와 같다" % name,
                  len(screen(p_text)) == len(rest) and not diff, diff[:2] or (len(screen(p_text)), len(rest)))

        # apply_carryover_plan 의 계획 — 바꾸지 않았다(사용자 결정 대기): BOM 이면 거절 그대로
        base, cmd = prepare(binary, top, specs["apply_carryover_plan"])
        plan = "examples/apply_carryover_plan/plan.json"
        p_rc, p_text, _ = go(binary, base, cmd)
        rc, text, outs = go(binary, base, cmd, plan)
        check("apply_carryover_plan · BOM 없는 계획 rc 0", p_rc == 0, p_text[-300:])
        check("★apply_carryover_plan · plan.json 에 BOM → rc 1 · 덱을 쓰지 않는다 · 「BOM 을 떼고 읽었다」 경고 없음(거절 그대로)",
              rc == 1 and not any(r.endswith(".k") for r in outs) and "UTF-8 BOM(" not in text,
              (rc, sorted(outs), [l for l in text.splitlines() if "ERROR" in l or "BOM" in l][:4]))

        # apply_carryover_plan 의 조각 — 떼고 경고로 받는다(2026-12-03 D15 사용자 결정 「다른 JSON 입력과 같은 꼴」 · 예전엔 rc 1
        #   「UTF-8 BOM 으로 시작한다 — 조각은 BOM 없이 싣는다」). 보고(JSON)는 경고 칸이 하나 늘므로 덱만 바이트로 견준다
        frag = "examples/apply_carryover_plan/fragment_4.k"
        p_rc, p_text, p_outs = go(binary, base, cmd)
        rc, text, outs = go(binary, base, cmd, frag)
        same = sorted(r for r in set(p_outs) | set(outs) if r.endswith(".k") and p_outs.get(r) != outs.get(r))
        check("★apply_carryover_plan · 조각 fragment_4.k 에 BOM → rc 0 · 산출 덱이 쌍둥이와 바이트로 같다 · BOM 없음",
              p_rc == 0 and rc == 0 and not same and any(r.endswith(".k") for r in outs) and
              not any(BOM in d for d in outs.values()),
              (rc, same, [l for l in text.splitlines() if "ERROR" in l][:3] or text[-300:]))
        warn = [l for l in text.splitlines() if "UTF-8 BOM" in l]
        check("apply_carryover_plan · 조각 · 「UTF-8 BOM」 경고가 딱 한 줄 · 조각 이름을 댄다",
              len(warn) == 1 and "fragment_4.k" in warn[0] and "[WARN]" in warn[0], warn or text[-300:])
        rest = screen("\n".join(l for l in text.splitlines() if "UTF-8 BOM" not in l))
        diff = [(a, b) for a, b in zip(screen(p_text), rest) if a != b]
        check("apply_carryover_plan · 조각 · 경고 줄을 빼면 화면이 쌍둥이와 같다",
              len(screen(p_text)) == len(rest) and not diff, diff[:2] or (len(screen(p_text)), len(rest)))
    finally:
        shutil.rmtree(top, ignore_errors=True)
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
