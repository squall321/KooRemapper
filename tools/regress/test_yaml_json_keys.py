#!/usr/bin/env python3
# 설정 YAML 의 흐름 꼴에서 쌍점 뒤에 빈칸이 없는 JSON 꼴 키("E":210000)를 빈칸 있는 꼴과 같게 읽는지 산출로 재는 회귀 시험
"""**JSON 꼴의 키** (2026-12-26 · 다시 검토 13번).

왜 이 시험이 있나.

  YAML 은 흐름 꼴 안의 따옴표 키 뒤에 빈칸이 없어도 받는다(JSON 을 그대로 붙여 넣은 꼴 — `json.dumps(..., separators=(",", ":"))`). 줄 꼴로 펴는 구역은 그 키를 `E":210000` 이라는
  모르는 키로 읽어 버리고 덱의 재질로 셈했다 — [WARN] 한 줄뿐이고 rc 0 이었다.

무엇을 보나(★ 는 옛 바이너리에서 빨갛다) — 설정마다 빈칸 있는 꼴 · 없는 꼴 · 여러 줄 꼴의 산출이 같고, 그 구역을 뺀 산출과는 다르다(값이 정말 쓰였다).
  K-1 ★squeeze · assemble 의 material · K-2 항목 안의 값(contact 의 slave) · K-3 ★두 겹 구역(battery 의 materials — 옛 판은 어느 꼴이든 버렸다) · K-4 ★값 안의 쌍점과 쉼표(map 의 prestress output "a:1,b.dynain")는 글자 그대로

usage: test_yaml_json_keys.py <KooRemapper 바이너리>
"""
import json
import os
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import Case, Grid, deck, rows  # noqa: E402


def body():
    g, els = Grid(), []
    for p in (1, 2):
        for i in range(2):
            els += rows(len(els) + 1, p, g.hexa(i, 0, p - 1))
    return deck([x for p in (1, 2) for x in ("*PART", "p%d" % p, ("c", p, 1, 1))] + ["*SECTION_SOLID", ("c", 1, 1), "*MAT_ELASTIC", ("c", 1, "7.85e-9", "1000.0", "0.3"), "*ELEMENT_SOLID"] + els, g)


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    c = Case(sys.argv[1], "json_keys")
    c.put("m.k", body())
    keep, home = {"m.k", "c.yaml"}, os.path.dirname(c.path("m.k"))

    def go(args, text):
        for f in os.listdir(home):
            if f not in keep:
                os.remove(c.path(f))
        c.put("c.yaml", text)
        rc, log = c.run(*args)
        out = {f: "\n".join(l for l in open(c.path(f), encoding="utf-8").read().split("\n") if "Date" not in l) for f in sorted(os.listdir(home)) if f not in keep}
        return rc, out, log

    def forms(v):
        return (("빈칸 있음", json.dumps(v, ensure_ascii=False)), ("빈칸 없음", json.dumps(v, separators=(",", ":"), ensure_ascii=False)),
                ("작은따옴표 · 빈칸 없음", json.dumps(v, separators=(",", ":"), ensure_ascii=False).replace('"', "'")), ("여러 줄", json.dumps(v, separators=(",", ":"), indent=2, ensure_ascii=False).replace("\n", "\n    ")))

    sq = "parts:\n  - pid: 1\n    eps_x: -0.01\n"
    ops = "operations:\n  - type: squeeze\n    target_pid: 1\n    eps_x: -0.01\n    prestress: true\n"
    con = lambda t: "  - action: create\n    type: automatic_surface_to_surface\n    friction: 0.25\n    title: tie\n    slave: %s\n    master: {pids: [2]}\n" % t
    alone, asm = (lambda t: "model: m.k\noutput: o.k\ncontacts:\n" + con(t)), (lambda t: "base_model: m.k\noutput: o\noperations:\n  - type: contact\n    actions:\n" + "".join("    %s\n" % l for l in con(t).splitlines()))
    mat = {"E": 210000, "nu": 0.45}
    c.run("generate", "--dim-i", "10", "--dim-j", "4", "arc", "demo")
    keep |= set(os.listdir(home))
    CASES = (   # 이름 · 인자 · 설정(그 구역의 글을 넣는 자리) · 값 · 대조(그 값을 빼거나 바꾼 글 — 산출이 달라야 값이 쓰인 것이다)
        ("K-1 ★squeeze 의 material", ("squeeze", "m.k", "c.yaml", "o"), lambda t: "material: %s\n" % t + sq, mat, sq),
        ("K-1 ★assemble 의 material", ("assemble", "c.yaml"), lambda t: "base_model: m.k\noutput: o\nmaterial: %s\n" % t + ops, mat, "base_model: m.k\noutput: o\n" + ops),
        ("K-2 contact 의 slave", ("contact", "c.yaml"), alone, {"pid": 1, "as_segment": True}, alone("{pid: 1}")),
        ("K-2 assemble contact 의 slave", ("assemble", "c.yaml"), asm, {"pid": 1, "as_segment": True}, asm("{pid: 1}")),
        ("K-3 battery 의 materials", ("battery", "c.yaml"), lambda t: "output: o\nphase: 1\nmodel_type: stacked\nmaterials: %s\n" % t, {"al_cc": {"E": 50000, "nu": 0.31}}, "output: o\nphase: 1\nmodel_type: stacked\n"),
        ("K-4 ★map 의 prestress", ("map", "c.yaml"), lambda t: "bent: demo_bent.k\nflat: demo_flat.k\noutput: o.k\nprestress: %s\n" % t, {"output": "a:1,b.dynain", "E": 1000.0, "nu": 0.2}, "bent: demo_bent.k\nflat: demo_flat.k\noutput: o.k\n"),
    )
    for name, args, text, value, other in CASES:
        got = {k: go(args, text(t)) for k, t in forms(value)}
        ref = got["빈칸 있음"]
        for k, g in got.items():
            star = "★" if "★" in name and k != "빈칸 있음" else ""
            c.check("%s%s · %s — 빈칸 있는 꼴과 산출이 같다" % (star, name.replace("★", ""), k), g[0] == ref[0] == 0 and g[1] and g[1] == ref[1] and "모르는 키" not in g[2], (g[0], sorted(g[1]), [l for l in g[2].splitlines() if "WARN" in l or "ERROR" in l][:3]))
        bare = go(args, other)
        c.check("%s%s — 그 값을 뺀 산출과 다르다(값이 쓰였다)" % ("★" if "K-3" in name else "", name.replace("★", "")), bare[0] == 0 and bare[1] != ref[1], (bare[0], sorted(bare[1]), bare[2][-300:]))
    c.check("★K-4 산출 이름 a:1,b.dynain 이 글자 그대로다", "a:1,b.dynain" in ref[1], sorted(ref[1]))
    return c.done()


if __name__ == "__main__":
    sys.exit(main())
