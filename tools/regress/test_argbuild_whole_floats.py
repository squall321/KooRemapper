#!/usr/bin/env python3
# 플랫폼(argbuild)이 정수 칸의 2.0 을 정수로 써서 넘기는지 — 카탈로그 예제의 정수를 실수로 바꾼 변형이 원래 예제와 같은 rc · 산출인지 보는 회귀 시험
"""정수 칸의 2.0 (2026-12-14 · 사용자 결정 U1 「플랫폼(argbuild)이 소수부가 0 인 실수를 정수로 써서 넘긴다(None 빼기와 같은 자리 · 실수 칸은
`2` 를 받으므로 뜻이 같다) — 바이너리 규칙과 사람이 쓴 YAML 의 `1.5` rc 1 은 그대로」).

왜 이 시험이 있나.

  Q3(2026-12-13)부터 바이너리의 정수 칸은 값 전체가 정수여야 한다 — `2.0` 은 rc 1. 잡 인자(JSONB)나 MCP 손님은 정수를 2.0 으로 실어 올 수
  있는데, 플랫폼 길(argbuild)이 그것을 `2.0` 으로 그대로 써서 rc 1 이 났다(검토 rvcpp11 — 카탈로그 예제의 정수 칸을 실수로 바꾸면 bend ·
  indent · formstrain · warpage · offset · convert · refine · disconnect · iga · assemble · restack 열하나가 rc 1, 운영 판은 rc 0). 이제
  argbuild 가 소수부가 0 인 실수를 정수로 쓴다(platform/core/kooremapper_core/argbuild.py 의 _whole_floats_as_int).

무엇을 보나.
  W-1 카탈로그 예제마다(바깥 op 제외 · 인자에 정수가 있는 것) 인자의 정수를 모두 실수로 바꾼 변형을 플랫폼 길(JSONB 키 차례 → argbuild)로
      지어 돌린다 → rc 와 산출 지문이 원래 예제와 같다(스테이징 · 지문은 test_newline_matrix · tools/deck_manifest 그대로).
  W-2 검토가 짚은 열하나 op 의 변형은 rc 0.

usage: test_argbuild_whole_floats.py <KooRemapper 바이너리>
"""
import copy
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(REPO, "platform", "core"))

import deck_manifest as dm  # noqa: E402

nlm = dm.nlm
FAILS, OKS = [], []
REVIEWED = ("bend", "indent", "formstrain", "warpage", "offset", "convert", "refine", "disconnect", "iga", "assemble", "restack")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))


def jsonb(o):
    """잡 인자(JSONB)가 돌려주는 키 차례 — 길이 · 바이트 차례(플랫폼 길 그대로)."""
    if isinstance(o, dict):
        return {k: jsonb(o[k]) for k in sorted(o, key=lambda k: (len(k.encode()), k.encode()))}
    if isinstance(o, list):
        return [jsonb(x) for x in o]
    return o


def floats(o):
    """정수를 모두 실수로(bool 은 그대로)."""
    if isinstance(o, dict):
        return {k: floats(v) for k, v in o.items()}
    if isinstance(o, list):
        return [floats(v) for v in o]
    return float(o) if isinstance(o, int) and not isinstance(o, bool) else o


def run_once(binary, op, args, env, build_command):
    folder = nlm.resolve_folder(op.get("example_folder"))
    d = tempfile.mkdtemp(prefix="wf_%s_" % op["name"])
    try:
        if folder and os.path.isdir(folder):
            why = nlm.stage(op["name"], folder, d)
            if why:
                return {"skip": "stage: " + why}
        if op["name"] in nlm.PREP:
            rc, _o = nlm.run_op(binary, d, nlm.PREP[op["name"]][0], env)
            if rc != 0:
                return {"skip": "prep rc %s" % rc}
        b = build_command(op["name"], jsonb(args), Path(d))
        if getattr(b, "error", None):
            return {"rc": None, "err": str(b.error)[:300], "files": {}}
        rc, o = nlm.run_op(binary, d, b.argv, env)
        files = {fn: dm.digest(os.path.join(d, fn)) for fn in sorted(os.listdir(d))
                 if os.path.isfile(os.path.join(d, fn)) and fn != "config.yaml"}
        errs = [line[:240] for line in (o or "").splitlines() if "ERROR" in line][-1:]
        return {"rc": rc, "err": " | ".join(errs), "files": files}
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    try:
        from kooremapper_core.argbuild import build_command
    except Exception as exc:  # noqa: BLE001
        print("argbuild 를 못 불러왔다(파이썬 계층 필요): %s" % exc)
        return 1
    env = dict(os.environ)
    g = nlm.gmsh_path()
    if g:
        env["KOOREMAPPER_GMSH"] = g
    ops = json.load(open(nlm.CATALOG, encoding="utf-8"))["operations"]
    seen = []
    print("W-1 · W-2 — 카탈로그 예제의 정수를 실수로 바꾼 변형 대 원래 예제(플랫폼 길 · rc · 산출 지문)")
    for op in ops:
        args = (op.get("example") or {}).get("args")
        if op.get("invocation") == "external" or not isinstance(args, dict):
            continue
        varied = floats(copy.deepcopy(args))
        if repr(varied) == repr(args):
            continue
        plain = run_once(binary, op, args, env, build_command)
        var = run_once(binary, op, varied, env, build_command)
        if "skip" in plain or "skip" in var:
            print("  %-28s 건너뜀 — %s" % (op["name"], plain.get("skip") or var.get("skip")))
            continue
        seen.append(op["name"])
        check("W-1 %-14s 실수 변형 rc %s · 원래 rc %s · 산출 같음" % (op["name"], var["rc"], plain["rc"]),
              var["rc"] == plain["rc"] and var["files"] == plain["files"], "변형: %s · 원래: %s" % (var["err"], plain["err"]))
        if op["name"] in REVIEWED:
            check("W-2 %-14s 실수 변형 rc 0" % op["name"], var["rc"] == 0, var["err"])
    check("W-2 검토의 열하나 op 을 모두 돌렸다", all(n in seen for n in REVIEWED), sorted(set(REVIEWED) - set(seen)))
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
