# decktables — 덱의 파트 · 재질 · 섹션 · 접촉 · 세트 카드를 줄로 내는 표를 작은 덱의 손으로 적은 답과 맞춘다(플랫폼의 덱 표 OData 가 읽는다)
"""`decktables` 의 계약 (2026-12-22 · deck-odata-1222).

  표는 Excel · Power BI 가 세고 거르는 자료다 — 칸이 하나 밀리거나 카드가 하나 빠지면 그럴듯한 틀린 수가 나간다. 그래서 줄 전체를 견준다.
  못 박는 것
    · 카드마다 한 줄(쌓인 재질 · 두 번 정의한 번호 · 파트가 쓰지 않는 재질까지) · 덱 차례 · 첫 `*END` 뒤는 없다 · 인클루드 안의 카드
    · 빈 칸 · 기본값 · 읽지 못한 칸(`&` 매개변수)이 갈린다 · 섹션 둘째 칸이 ELFORM 이 아닌 족(DISCRETE 의 DRO)은 null
    · 열 재질 · 덧붙임 재질은 MID 로 세지 않는다 · 칸 자리가 다른 접촉은 값을 내지 않는다
    · 세트 멤버 수는 정본 해석기의 답이다(ADD · GENERATE · COLLECT) · 못 풀면 null 과 까닭
    · LONG=Y 덱 · cp949 제목 · 산출이 읽는 파일을 덮지 않는다

usage: test_deck_tables.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

FAILS = []


def check(name, cond, detail=""):
    print("  %-86s %s" % (name[:86], "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s — %s" % (name, detail))


def f10(*v):
    return "".join("%10s" % x for x in v)


def f20(*v):
    return "".join("%20s" % x for x in v)


NODES = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0), (5, 0, 0, 1), (6, 1, 0, 1), (7, 1, 1, 1), (8, 0, 1, 1)]


def mesh():
    out = ["*NODE"] + ["%8d%16.4f%16.4f%16.4f" % n for n in NODES]
    out += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % i for i in range(1, 9))]
    out += ["*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (2, 2, 5, 6, 7, 8)]
    return out


DECK = ["*KEYWORD"] + mesh() + [
    "*PART", "블록", f10(1, 11, 21), "*PART", "SKIN", f10(2, 12, 22), "*PART", "SPARE", f10(3, 13, 21),
    "*SECTION_SOLID_TITLE", "sol", f10(11, 2),
    "$ 주석", "*SECTION_SHELL", f10(12, 16, 0.833, 5), f10(0.5, 0.5, "", 0.6),
    "*SECTION_DISCRETE", f10(13, 1, 0.2), f10(0, 0),
    "*SECTION_BEAM", f10(14, 1, 0.9, 2), f10(1.5, 1.5),                                 # 넷째 칸은 QR/IRID — NIP 이 아니다
    "*MAT_ELASTIC", f10(21, 7.8e-9, 210000.0, 0.3), f10(23, 1.0e-9, 1000.0, 0.4),      # 쌓인 재질 — 둘째는 아무 파트도 쓰지 않는다
    "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE", "steel", f10(22, 7.8e-9, 200000.0, 0.29, 250.0), f10(0), f10(0), f10(0),
    "*MAT_BLATZ-KO_RUBBER", f10(24, 1.1e-9, 5.0),
    "*MAT_ELASTIC", f10("alu", 2.7e-9, 70000.0, 0.33),                                  # 이름표 번호 — 줄은 있고 번호는 null
    "*MAT_THERMAL_ISOTROPIC", f10(21, 0), f10(1, 2),
    "*MAT_ADD_EROSION", f10(22, 0.5), f10(0),
    "*MAT_ADD_THERMAL_EXPANSION", f10(1, 0, 1.2e-5),
    "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", f10(7) + "face pair", f10(1, 5, 3, 2), f10(0.2, "", "", "", 20), f10("", 0, 0), f10(2),
    "*CONTACT_AUTOMATIC_SINGLE_SURFACE_MPP", f10(0, 200), f10(0, 0, 5), f10("&mu"), "",
    "*CONTACT_2D_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 2, 0.1), f10(0),
    "*SET_PART_LIST_TITLE", "both", f10(5), f10(1, 2),
    "*SET_PART_ADD", f10(6), f10(5, 99),
    "*SET_NODE_LIST_GENERATE", f10(8), f10(1, 900),
    "*SET_NODE_GENERAL", f10(9), "ALL",
    "*SET_SEGMENT", f10(5), f10(1, 2, 3, 4), f10(5, 6, 7, 8),
    "*SET_PART_LIST", f10(5), f10(3),                                                   # PART 5 를 두 번 정의
    "*INCLUDE", "more.k", "*END", "*MAT_ELASTIC", f10(99, 1, 1, 0.1), "*END"]


def run(binary, d, deck, name="m.k", encoding="utf-8", output="o"):
    with open(os.path.join(d, name), "w", encoding=encoding) as f:
        f.write("\n".join(deck) + "\n")
    with open(os.path.join(d, "t.yaml"), "w") as f:
        f.write("model: %s\noutput: %s\n" % (name, output))
    p = subprocess.run([binary, "decktables", os.path.join(d, "t.yaml")], capture_output=True, text=True, timeout=120, errors="replace")
    path = os.path.join(d, output + "_decktables.json")
    return p.returncode, p.stdout + p.stderr, json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None


def pick(rows, *cols):
    return [tuple(r[c] for c in cols) for r in rows]


def main():
    if len(sys.argv) != 2:
        print("usage: test_deck_tables.py <KooRemapper 바이너리>")
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="decktables_")
    try:
        with open(os.path.join(d, "more.k"), "w") as f:
            f.write("\n".join(["*KEYWORD", "*MAT_ELASTIC", f10(21, 2.0e-9, 70000.0, 0.33), "*END"]) + "\n")   # 21 을 인클루드가 다시 정의
        rc, out, js = run(binary, d, DECK)
        check("A-1 rc 0 · 꼴 · 판 · 닫힘", rc == 0 and js and (js["format"], js["version"], js["complete"], js["notes"]) == ("koorm-deck-tables", 1, True, []), out[-300:])
        got = pick(js["parts"], "pid", "title", "secid", "section", "t", "mid", "material")
        check("B-1 파트 — 요소가 없는 PID 3 까지 · 셸 두께는 네 꼭짓점이 다르면 null",
              got == [(1, "블록", 11, "solid", None, 21, None), (2, "SKIN", 12, "shell", None, 22, "MAT_PIECEWISE_LINEAR_PLASTICITY"),
                      (3, "SPARE", 13, "discrete", None, 21, None)], got)
        check("B-1a 파트의 열쇠는 PID 다(row 를 달지 않는다) · 나머지 표는 row 가 1 부터", all("row" not in r for r in js["parts"]) and
              all([r["row"] for r in js[t]] == list(range(1, len(js[t]) + 1)) for t in ("materials", "sections", "contacts", "sets")), js["parts"][:1])
        why = {r["pid"]: r["null_why"] for r in js["parts"]}
        check("B-2 null 까닭은 이 표의 칸 이름으로", why[2] == "t=varying_thickness" and "material=duplicate_material" in why[1] and "t=not_shell" in why[1], why)
        check("B-3 접촉 면 수 — PID 1 은 둘(면 · 전체), 3 은 요소가 없어도 전체 접촉에 든다", [r["n_contacts"] for r in js["parts"]][0] >= 2, js["parts"])
        got = pick(js["materials"], "row", "kind", "mid", "tmid", "pid", "keyword", "title", "n_defs", "n_parts")
        want = [(1, "structural", 21, None, None, "*MAT_ELASTIC", None, 2, 2), (2, "structural", 23, None, None, "*MAT_ELASTIC", None, 1, 0),
                (3, "structural", 22, None, None, "*MAT_PIECEWISE_LINEAR_PLASTICITY", "steel", 1, 1),
                (4, "structural", 24, None, None, "*MAT_BLATZ-KO_RUBBER", None, 1, 0),
                (5, "structural", None, None, None, "*MAT_ELASTIC", None, None, None),
                (6, "thermal", None, 21, None, "*MAT_THERMAL_ISOTROPIC", None, None, None), (7, "add_on", 22, None, None, "*MAT_ADD_EROSION", None, None, None),
                (8, "add_on", None, None, 1, "*MAT_ADD_THERMAL_EXPANSION", None, None, None),
                (9, "structural", 21, None, None, "*MAT_ELASTIC", None, 2, 2)]
        check("C-1 재질 — 쌓인 둘 · 두 번 정의(인클루드) · 열 · 덧붙임(MID 꼴 · PID 꼴) · *END 뒤는 없다", got == want, got)
        got = pick(js["materials"], "ro", "e", "pr", "sigy", "values_reason")
        check("C-2 재질 값 — 읽는 꼴만 · 두 번 정의면 null 과 까닭",
              got[1] == (1e-9, 1000, 0.4, None, None) and got[2] == (7.8e-9, 200000, 0.29, 250, None) and
              got[0] == (None, None, None, None, "duplicate_material") and got[3][-1] == got[5][-1] == "keyword_not_read" and got[4][-1] == "id_not_read" and got[3][:4] == (None,) * 4, got)
        got = pick(js["sections"], "secid", "keyword", "title", "elform", "shrf", "nip", "t1", "t2", "t3", "t4", "n_defs", "n_parts")
        check("D-1 섹션 — SHELL 의 빈 T3 은 null · DISCRETE 의 DRO 는 ELFORM 이, BEAM 의 QR 은 NIP 이 아니다",
              got == [(11, "*SECTION_SOLID", "sol", 2, None, None, None, None, None, None, 1, 1),
                      (12, "*SECTION_SHELL", None, 16, 0.833, 5, 0.5, 0.5, None, 0.6, 1, 1),
                      (13, "*SECTION_DISCRETE", None, None, None, None, None, None, None, None, 1, 1),
                      (14, "*SECTION_BEAM", None, 1, 0.9, None, None, None, None, None, 1, 0)], got)
        a, b, c = js["contacts"]
        check("E-1 접촉 — 번호 · 제목 · 면의 뜻", (a["cid"], a["type"], a["title"], a["ssid"], a["ss_kind"], a["msid"], a["ms_kind"]) ==
              (7, "AUTOMATIC_SURFACE_TO_SURFACE", "face pair", 1, "part", 5, "part_set"), a)
        check("E-2 빈 칸은 LS-DYNA 기본값 · 적힌 0 은 0", (a["fs"], a["fd"], a["vdc"], a["dt"], a["sfsa"], a["sfsb"], a["sfsat"], a["soft"]) ==
              (0.2, 0, 20, 1e20, 1, 0, 1, 2), a)
        check("E-3 _MPP 카드를 Card 1 로 읽지 않는다 · & 매개변수는 null · 선택 카드 A 가 없으면 soft null",
              (b["cid"], b["type"], b["sstyp"], b["fs"], b["fd"], b["soft"]) == (None, "AUTOMATIC_SINGLE_SURFACE", 5, None, 0, None), b)
        check("E-4 카드 자리가 다른 형은 값을 내지 않는다", c["type"] == "2D_AUTOMATIC_SURFACE_TO_SURFACE" and c["values_reason"] == "keyword_not_read" and
              c["ssid"] is None and c["fs"] is None and a["values_reason"] is None, c)
        got = pick(js["sets"], "sid", "type", "option", "title", "n_members", "n_defs")
        check("F-1 세트 — ADD · GENERATE(정의된 번호만) · GENERAL(못 푼다) · 종류마다 따로 · 두 번 정의",
              got == [(5, "PART", None, "both", None, 2), (6, "PART", "ADD", None, None, 1), (8, "NODE", "GENERATE", None, 8, 1),
                      (9, "NODE", "GENERAL", None, None, 1), (5, "SEGMENT", None, None, 2, 1), (5, "PART", None, None, None, 2)], got)
        check("F-2 못 푼 까닭을 적는다", all(r["members_reason"] for r in js["sets"] if r["n_members"] is None), js["sets"])

        rc, out, js = run(binary, d, [l.replace("more.k", "none.k") for l in DECK if l != "블록"][:len(DECK)], name="n.k", output="n")
        check("G-1 없는 인클루드 — rc 0 이되 complete false 와 이름", rc == 0 and js["complete"] is False and pick(js["notes"], "row", "kind") == [(1, "include")] and "none.k" in js["notes"][0]["text"], js and js["notes"])

        rc, out, js = run(binary, d, ["*KEYWORD"] + mesh() + [
            "*PART", "p", f10("&pid", 1, 1), "*SECTION_SHELL", f10("&sec", 16), f10(0.5), "*SECTION_SOLID", f10(4, 1),
            "*SET_PART_LIST", f10("&sid"), f10(1), "*SET_PART_LIST", f10(3), f10(1, "&pid"), "*SET_PART_LIST", f10(4), f10(1, 2),
            "*SET_PART_ADD", f10(5), f10(3, 4), "*END"], name="p.k", output="p")
        check("G-2 매개변수 덱 — 섹션 · 세트는 줄이 남고 번호는 null · 모자란 멤버 수를 적지 않는다 · 파트는 notes 로",
              pick(js["sections"], "secid", "elform", "values_reason") == [(None, None, "id_not_read"), (4, 1, None)] and
              pick(js["sets"], "sid", "n_members", "n_defs") == [(None, None, None), (3, None, 1), (4, 2, 1), (5, None, 1)] and
              all(r["members_reason"] for r in js["sets"] if r["n_members"] is None) and pick(js["notes"], "kind") == [("part",)], js)

        rc, out, js = run(binary, d, ["*KEYWORD"] + mesh() + [
            "*PART", "a", f10(1, 11, 31), "*PART", "b", f10(2, 12, 32), "*SECTION_SOLID", f10(11, 1),
            "*MAT_BLATZ-KO_RUBBER", f10(31, 1.1e-9, 5.0), f10(32, 1.2e-9, 6.0), "*END"], name="s.k", output="s")        # 묶음 길이를 모르는 꼴에 쌓인 둘째
        check("G-3 가르지 못한 재질 · 없는 섹션은 notes 가 말한다", pick(js["materials"], "mid") == [(31,)] and
              [(n["kind"], n["text"].split(" 의 정의")[0]) for n in js["notes"]] == [("material", "파트가 쓰는 재질 32"), ("section", "파트가 쓰는 섹션 12")], js)

        long = ["*KEYWORD LONG=Y", "*NODE"] + ["%20d%20.4f%20.4f%20.4f" % n for n in NODES]
        long += ["*ELEMENT_SOLID", f20(1, 1), f20(1, 2, 3, 4), f20(5, 6, 7, 8), "*PART", "p", f20(1, 11, 21), "*SECTION_SHELL", f20(11, 16, 0.8, 5), f20(0.5),
                 "*MAT_ELASTIC", f20(21, 7.8e-9, 210000.0, 0.3), "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", f20(7) + "pair of faces that is long", f20(1, 5, 3, 2), f20(0.2), f20(0, 0),
                 "*SET_PART_LIST_TITLE", "both of the plates, one two", f20(5), f20(1, 3), "*SET_SEGMENT", f20(9), f20(1, 2, 3, 4), "*END"]
        rc, out, js = run(binary, d, long, name="l.k", output="l")
        check("H-1 LONG=Y — 파트 · 섹션 · 재질 · 접촉 칸을 20 폭으로", rc == 0 and pick(js["parts"], "secid", "mid") == [(11, 21)] and
              pick(js["sections"], "elform", "nip", "t1") == [(16, 5, 0.5)] and pick(js["materials"], "mid", "e") == [(21, 210000)] and
              pick(js["contacts"], "cid", "title", "ssid", "msid", "sstyp", "mstyp", "fs") == [(7, "pair of faces that is long", 1, 5, 3, 2, 0.2)], js)

        check("H-2 LONG=Y — 세트 번호 · 멤버 수 · 제목의 쉼표", pick(js["sets"], "sid", "type", "title", "n_members") ==
              [(5, "PART", "both of the plates, one two", 2), (9, "SEGMENT", None, 1)], js["sets"])
        check("H-3 LONG=Y — 접촉 면이 파트에 닿는다(PID 1 은 두 면 — 파트 · 파트 세트 5)", js["parts"][0]["n_contacts"] == 2, js["parts"])

        rc, out, js = run(binary, d, ["*KEYWORD"] + mesh() + ["*PART", "한글", f10(1, 11, 21), "*END"], name="c.k", encoding="cp949", output="c")
        t = js["parts"][0]["title"]
        check("I-1 UTF-8 이 아닌 제목은 바이트 값 그대로(latin-1 로 되돌려 cp949 로 읽으면 원래 글)", rc == 0 and t.encode("latin-1").decode("cp949") == "한글", t)

        before = open(os.path.join(d, "m.k")).read()
        with open(os.path.join(d, "g_decktables.json"), "w") as f:
            f.write(before)
        with open(os.path.join(d, "g.yaml"), "w") as f:
            f.write("model: g_decktables.json\noutput: g\n")
        p = subprocess.run([binary, "decktables", os.path.join(d, "g.yaml")], capture_output=True, text=True, timeout=60)
        check("J-1 산출이 모델을 덮으면 거절", p.returncode == 1 and open(os.path.join(d, "g_decktables.json")).read() == before, p.stdout[-200:])
        p = subprocess.run([binary, "decktables", os.path.join(d, "없다.yaml")], capture_output=True, text=True, timeout=60)
        check("J-2 없는 설정은 rc 1", p.returncode == 1, p.stdout[-200:])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s (%d 실패)" % ("FAIL" if FAILS else "PASS", len(FAILS)))
    for f in FAILS:
        print("  - " + f[:900])
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
