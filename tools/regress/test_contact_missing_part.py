#!/usr/bin/env python3
# 접촉이 덱에 없는 파트를 가리키는지 · contact analyze 의 파트별 표가 세그먼트 세트 · 뺀 세트 · 인클루드까지 맞는지 본다
"""왜 이 시험이 있나 (2026-12-25 · 도구 설명만 보고 일한 AI 점검이 찾았다).

  접촉의 상대 면(MSTYP 3)이 덱에 없는 파트 20 인데 `info` 가 「미정의 참조 0건」 이라 했고, `contact analyze` 는 세그먼트 세트로 묶인 파트를
  「no contact (!)」 로 적었다. 솔버가 그 덱에서 멈추는지는 재지 못해 의심으로만 말한다(rc · --strict 와 무관).

usage: test_contact_missing_part.py <KooRemapper 바이너리>
"""
import json
import os
import re
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS = []


def check(name, cond, detail=""):
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-96s %s" % (name, "OK" if cond else "FAIL"))


def c10(*v):
    return "".join("%10s" % x for x in v)


def box(n0, e0, pid, x0):
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    return (["*NODE"] + ["%8d%16.4f%16.4f%16.4f" % (n0 + i, x0 + x, y, z) for i, (x, y, z) in enumerate(pts)]
            + ["*ELEMENT_SOLID", "%8d%8d" % (e0, pid) + "".join("%8d" % (n0 + i) for i in range(8))])


def part(pid):
    return ["*PART", "p%d" % pid, c10(pid, 1, 1)]


BASE = ["*KEYWORD", *box(1, 1, 1, 0.0), *box(11, 2, 2, 1.0), *box(21, 3, 3, 5.0), *part(1), *part(2), *part(3),
        "*SECTION_SOLID", c10(1, 1), "*MAT_ELASTIC", c10(1, 7.8e-9, 210000, 0.3)]


def contact(cid, title, a, b, ta, tb, kind="TIED_SURFACE_TO_SURFACE"):
    return ["*CONTACT_%s_ID" % kind, "%10d%s" % (cid, title), c10(a, b, ta, tb), c10(0.0), c10(0.0)]


def main():
    binary = os.path.abspath(sys.argv[1])

    def run(args, files):
        d = tempfile.mkdtemp(prefix="cmp_")
        for name, lines in files.items():
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write("\n".join(lines) + "\n")
        p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        return p.returncode, p.stdout + p.stderr, d

    def info(*more, **files):
        return run(["info", "d.k", "--strict"], {"d.k": [*BASE, *[l for m in more for l in m], "*END"], **files})[:2]

    print("info — 접촉의 파트 면")
    for kind in ("TIED_SURFACE_TO_SURFACE", "AUTOMATIC_SURFACE_TO_SURFACE", "TIED_SURFACE_TO_SURFACE_OFFSET", "AUTOMATIC_NODES_TO_SURFACE"):
        rc, out = info(contact(7, "top", 1, 20, 3, 3, kind))
        check("%s 의 master 가 없는 파트 20 → 의심 한 건 · rc 0" % kind, rc == 0 and "의심 1건은 아래" in out and
              re.search(r"의심 line \d+ \*CONTACT_%s_ID: master 면이 가리키는 파트 20 " % kind, out), out)
    rc, out = info(contact(7, "top", 20, 21, 3, 3))
    check("두 면이 다 없으면 두 건", rc == 0 and "의심 2건은 아래" in out and "slave 면이 가리키는 파트 20 " in out and "master 면이 가리키는 파트 21 " in out, out)
    check("플랫폼이 미정의 참조로 읽는 줄 꼴이 아니다", not re.search(r"^  line \d+ \*", out, re.M), out)
    rc, out = info(contact(7, "top", 1, 2, 3, 3))
    check("있는 파트면 조용하다", rc == 0 and "의심" not in out and "미정의 참조 0건)" in out, out)
    rc, out = info(contact(7, "top", 1, 99, 3, 2))
    check("없는 세트는 전처럼 rc 1", rc == 1 and "세트 99 이 정의되지 않았습니다" in out, out)
    rc, out = info(["*PARAMETER", "Ipx".ljust(10) + "%10d" % 20, "*PART", "p", "      &px         1         1"], contact(7, "top", 1, 20, 3, 3))
    check("파트 번호를 매개변수로 적은 *PART 가 있으면 말하지 않는다", "파트 20 의 *PART 를" not in out, out)
    rc, out = info(["*CONTACT_2D_AUTOMATIC_SURFACE_TO_SURFACE", c10(1, 2, 3, 3), c10(0.0)])
    check("Card 1 의 꼴이 다른 2D 접촉은 파트 면으로 읽지 않는다", "*PART 를 덱에서" not in out, out)
    rc, out = info(["*INCLUDE", "more.k"], contact(7, "top", 1, 20, 3, 3), **{"more.k": ["*KEYWORD", *box(31, 4, 20, 9.0), *part(20), "*END"]})
    check("인클루드가 정의한 파트면 조용하다", rc == 0 and "의심" not in out, out)
    rc, out = info(["*INCLUDE", "gone.k"], contact(7, "top", 1, 20, 3, 3))
    check("못 읽은 인클루드가 있으면 그 안에 있을 수 있다고 한다", "읽지 못한 *INCLUDE 안에도 없으면" in out, out)

    print("modelmeta — 레시피의 못 푼 면")
    deck = [*BASE, *contact(7, "top", 1, 20, 3, 3), *contact(8, "side", 1, 2, 3, 3), "*END"]
    rc, out, d = run(["modelmeta", "m.yaml"], {"d.k": deck, "m.yaml": ["model: d.k", "output: o", "detect: false"]})
    half = json.load(open(os.path.join(d, "o_modelmeta.json"), encoding="utf-8"))["modeling_recipe"]["deck"]["unresolved"] if rc == 0 else None
    check("없는 파트를 가리키는 면 하나만", half is not None and [(u["id"], u["side"], u["why"]) for u in half] == [(7, "master", "덱에 없는 파트 20")], (half, out))

    print("contact analyze — 파트마다의 접촉")
    seg = ["*SET_SEGMENT", c10(5), c10(2, 3, 7, 6), "*SET_PART_LIST", c10(6), c10(3)]
    files = {"d.k": [*BASE, *seg, "*INCLUDE", "more.k", *contact(7, "top", 5, 2, 0, 3), *contact(8, "all", 6, 0, 6, 0, "AUTOMATIC_SINGLE_SURFACE"),
                     *contact(9, "gone", 1, 77, 3, 3), "*END"],
             "more.k": ["*KEYWORD", *box(31, 4, 20, 9.0), *part(20), *contact(12, "inner", 20, 3, 3, 3), "*END"],
             "a.yaml": ["model: d.k", "contacts:", "  - action: analyze"]}
    rc, out, _ = run(["contact", "a.yaml"], files)
    cover = dict(re.findall(r"^  PID (\d+): (.+)$", out[out.index("--- Coverage"):], re.M)) if "--- Coverage" in out else {}
    check("세그먼트 세트의 면 · 뺀 파트 세트까지 센다", rc == 0 and cover.get("1") == "slave[0], slave[1], slave[2]" and cover.get("2") == "master[0], slave[1]", (cover, out))
    check("인클루드의 파트와 접촉도 센다", cover.get("20") == "slave[1], slave[인클루드의 접촉 12]" and cover.get("3") == "master[인클루드의 접촉 12]", cover)
    check("없는 파트를 가리키는 면을 따로 말한다", "master[2] — 덱에 없는 파트 77" in out and "77" not in cover, out)
    check("제목과 CID 를 가른다", "Title: top (CID 7)" in out, out)

    print("\n" + ("모두 통과" if not FAILS else "실패 %d\n" % len(FAILS) + "\n".join(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
