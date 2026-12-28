#!/usr/bin/env python3
# 덱을 고쳐 쓰지 않는 명령이 `&변수` · `<식>` 으로 적은 절점 · 요소를 읽는지 — 수로 적은 덱과 같은 답을 낸다
"""LS-DYNA 는 *NODE · *ELEMENT 의 칸에도 매개변수를 받는다(Vol_I 36-9). 리더는 칸의 수만 읽어, 절점 하나의 번호를 `&n` 으로 적은 멀쩡한 덱을 `info --strict` 가 「없는
노드를 가리키는 요소」 라며 rc 1 로 막고 modelmeta · 덱 표 · 그림은 그 절점 · 요소가 빠진 답을 rc 0 으로 냈다(2026-12-28). 두 덱은 그 칸의 글자만 다르다.

usage: test_read_parameter_ids.py <KooRemapper 바이너리>
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elem_decks import FMTS, Case  # noqa: E402
from test_remesh_parameter_ids import FORMS, SPOTS, lines, param  # noqa: E402

YAML = {"modelmeta": "", "decktables": "", "surfview": "", "surfmesh": "", "section": "normal: [0, 0, 1]\npoint: [0, 0, 0.2]\n", "stackdiagram": "axis: z\nforce: true\n"}
SHA = re.compile(rb'"deck_sha256": *"[0-9a-f]+"')            # 덱의 지문은 글자가 다르니 다르다


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    t = Case(sys.argv[1], "read_par")
    q = [0]

    def answers(L, inc=None):
        """명령마다 (rc, 화면 글, 산출 파일들) — 덱 이름은 늘 m.k 다"""
        q[0] += 1                                                    # 「검사하지 않은 자리」 는 <식> 이 든 줄의 수라 견주지 않는다
        d = "c%d" % q[0]
        os.mkdir(t.path(d))
        t.put(d + "/m.k", "\n".join(L + ["*END", ""]))
        if inc:
            t.put(d + "/inc.k", "\n".join(["*KEYWORD"] + inc + ["*END", ""]))
        out = {}
        cwd, t.d = t.d, t.path(d)
        for cmd in ["info"] + list(YAML):
            if cmd != "info":
                t.put(cmd + ".yaml", "model: m.k\noutput: o_%s\n%s" % (cmd, YAML[cmd]))
            rc, log = t.run(*(["info", "m.k", "--strict"] if cmd == "info" else [cmd, cmd + ".yaml"]))
            files = {f: SHA.sub(b"", open(t.path(f), "rb").read()) for f in sorted(os.listdir(t.d)) if f.startswith("o_" + cmd)}
            out[cmd] = (rc, [x for x in log.splitlines() if "time" not in x.lower() and "검사하지 않은 자리" not in x], files)
        t.d = cwd
        return out

    def differ(a, b):
        return [c for c in a if a[c] != b[c]]

    for fmt in FMTS:
        for spot, at in SPOTS.items():
            _, was = lines(fmt, at, "&v")
            L, _ = lines(fmt)
            base = answers(L[:1] + param(was, fmt) + L[1:])
            if spot == "절점 번호":
                t.check("%s — 수로 적은 덱(견줄 것)은 모두 rc 0 이고 산출이 있다" % fmt, all(v[0] == 0 and (c == "info" or v[2]) for c, v in base.items()),
                        {c: (v[0], v[1][-2:]) for c, v in base.items() if v[0] or (c != "info" and not v[2])})
            for form, text in FORMS.items():
                L, _ = lines(fmt, at, text)
                got = answers(L[:1] + param(was, fmt) + L[1:])
                t.check("%s — %s %s 도 일곱 명령의 답이 같다" % (fmt, spot, form), got == base, (differ(base, got), [x for x in got["info"][1] if x not in base["info"][1]][:3]))
    # 정의가 인클루드에 · 메시가 인클루드에
    at = SPOTS["절점 번호"]
    N, was = lines("표준")[0], 5
    P = lines("표준", at, "&v")[0]
    v = param(was, "표준")
    for name, build in (("정의가 인클루드에", lambda L: (L[:1] + ["*INCLUDE", "inc.k"] + L[1:], v)), ("메시가 인클루드에", lambda L: (["*KEYWORD", *v, "*INCLUDE", "inc.k"], L[1:]))):
        a, b = answers(*build(N)), answers(*build(P))
        t.check("%s 있어도 답이 같다" % name, a == b and a["info"][0] == 0, (differ(a, b), a["info"][1][-3:]))
    # 값을 정할 수 없으면 지어내지 않는다
    for name, defs in (("정의가 없으면", []), ("정의마다 값이 다르면", param(5, "표준") + param(6, "표준"))):
        rc, log, _ = answers(P[:1] + defs + P[1:])["info"]
        t.check("%s info --strict 가 rc 1 이고 그 줄을 말한다" % name, rc == 1 and any("값을 정할 수 없다" in x and "&v" in x for x in log), log[:8])
    return t.done()


if __name__ == "__main__":
    sys.exit(main())
