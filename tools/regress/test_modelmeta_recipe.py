#!/usr/bin/env python3
# modelmeta JSON 의 modeling_recipe 칸(모델링 레시피 덱 반쪽 — 포털 계약 §3 · DF-RL3)이 덱과 맞고 deck_sha256 이 StepForge 덱 닫힘 지문과 같은 셈인지 보는 회귀 시험
"""modelmeta 의 `modeling_recipe`(2026-12-19 · 사용자 결정 물음 3 「modelmeta JSON 에 늘 더한다」 · 칸 이름은 검토 Q7).

왜 이 시험이 있나.
  레시피는 덱 PID 마다 「어떻게 모델링했나」 다 — CAD 반쪽은 StepForge, 덱 반쪽(섹션 · 두께 · 재질 · 접촉 · 연결)은 우리가 짓고 같은 덱으로
  잇는다. 잇는 열쇠가 `deck_sha256` 이다 — StepForge 덱 등록의 닫힘 지문(`core/deck_registry.fingerprint` — sha256(JSON {"includes": [{relpath,
  sha256}…], "main": {name, sha256}} · sort_keys · 빈칸 없음 · UTF-8 그대로))과 같은 셈이어야 두 반쪽이 한 덱으로 붙는다. 신탁은 이 시험이 따로 잰다.

무엇을 보나.
  R-1 예제 덱 — modeling_recipe 꼴(format · version · deck.from · always_null · unresolved) · PID 여덟 · secid · mid · section · t_mm 이 덱 카드와 같다 · origin
  R-2 인클루드 덱 — deck_sha256 이 인클루드 relpath · sha256 까지 든 지문과 같다 · 인클루드 안 파트도 줄이 있다
  R-3 못 찾는 인클루드 — deck_sha256 null(지문을 지어내지 않는다) · modeling_recipe 는 낸다
  R-4 빈 제목 *PART — 그 파트의 줄 · MID · 빈 제목
  R-5 비 UTF-8(cp949) 파트 제목 — JSON 이 유효하고 modeling_recipe 제목이 parts[] 의 제목과 같은 꼴(latin-1 \\u00XX)
  R-6 접촉 — 파트 세트로 건 SURFA 는 slave · part_set · set 번호

usage: test_modelmeta_recipe.py <KooRemapper 바이너리>
"""
import hashlib
import json
import re
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
EX = os.path.join(REPO, "examples", "apply_carryover_plan", "deck.k")
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[:300]))
    print("  %-70s %s" % (name[:70], "OK" if cond else "FAIL"))


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def fingerprint(main_name, main_sha, includes):
    doc = {"main": {"name": main_name, "sha256": main_sha}, "includes": [{"relpath": r, "sha256": s} for r, s in includes]}
    return hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def meta(binary, d, model):
    with open(os.path.join(d, "mm.yaml"), "w") as f:
        f.write("model: %s\noutput: mm\n" % model)
    p = subprocess.run([binary, "modelmeta", "mm.yaml"], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    try:
        raw = open(os.path.join(d, "mm_modelmeta.json"), "rb").read()
        return p.returncode, json.loads(raw.decode("utf-8")), p.stdout + p.stderr
    except (OSError, ValueError) as e:
        return p.returncode, {}, p.stdout + p.stderr + str(e)


def small(parts, extra=(), node0=1, elem0=1):
    """솔리드 육면체 하나씩의 파트들 — parts = [(pid, secid, mid, title)]."""
    L = ["*NODE"]
    n = node0
    els = []
    for k, (pid, _s, _m, _t) in enumerate(parts):
        ids = []
        for z in (0, 1):
            for (x, y) in ((0, 0), (1, 0), (1, 1), (0, 1)):
                L.append("%8d%16.6f%16.6f%16.6f" % (n, x + 2 * k, y, z))
                ids.append(n)
                n += 1
        els.append("%8d%8d" % (elem0 + k, pid) + "".join("%8d" % v for v in ids))
    L += ["*ELEMENT_SOLID"] + els
    for pid, sec, mid, title in parts:
        L += ["*PART", title, "%10d%10d%10d" % (pid, sec, mid)]
    return L + list(extra)


def main(binary):
    d = tempfile.mkdtemp(prefix="kr_mmr_")
    try:
        print("R-1 예제 덱")
        shutil.copy(EX, os.path.join(d, "deck.k"))
        rc, j, out = meta(binary, d, "deck.k")
        r = j.get("modeling_recipe") or {}
        check("R-1 rc 0 · modeling_recipe 칸 · format hwax-modeling-recipe v1", rc == 0 and r.get("format") == "hwax-modeling-recipe" and r.get("version") == 1, out[-300:])
        check("R-1 deck 묶음 — from own_deck · always_null {} · unresolved []", r.get("deck") == {"from": "own_deck", "always_null": {}, "unresolved": []}, r.get("deck"))
        check("R-1 deck_sha256 = 닫힘 지문(인클루드 없음)", r.get("deck_sha256") == fingerprint("deck.k", sha(os.path.join(d, "deck.k")), []), r.get("deck_sha256"))
        # source.deck_by — 판 글자에 빌드 커밋(git HEAD 앞 12자 · 모르면 unknown — 사용자 결정 12-19 RB 검토 Q8 · 꼴은 임시)
        check("R-1 source.deck_by = dynaforge@<판>+<빌드 커밋 12자>", re.fullmatch(r"dynaforge@\d+\.\d+\.\d+\+([0-9a-f]{12}|unknown)",
                                                                              str((r.get("source") or {}).get("deck_by"))) is not None, r.get("source"))
        # 덱 카드(이 시험의 읽기) — *PART 짝 · 섹션 키워드 · 셸 T1
        lines = open(os.path.join(d, "deck.k"), encoding="utf-8").read().split("\n")
        partc, secw, secT, kw, data = {}, {}, {}, None, []

        def flush():
            if kw in ("*PART", "*PART_TITLE"):
                for k in range(0, len(data) - 1, 2):
                    c = data[k + 1]
                    partc[int(c[0:10])] = (int(c[10:20]), int(c[20:30]), data[k].strip())
            elif kw and kw.startswith("*SECTION_"):
                t = 1 if kw.endswith("_TITLE") else 0
                sid = int(data[t][0:10])
                secw[sid] = kw[9:].split("_")[0].lower()
                if secw[sid] == "shell":
                    secT[sid] = float(data[t + 1][0:10])

        for ln in lines:
            if ln.startswith("*"):
                flush()
                kw, data = ln.strip().upper(), []
            elif not ln.startswith("$"):
                data.append(ln)
        flush()
        rows = {p["pid"]: p for p in r.get("parts", [])}
        ok = set(rows) == set(partc)
        bad = []
        for pid, (sec, mid, title) in partc.items():
            dk = rows.get(pid, {}).get("deck", {})
            if not (dk.get("secid") == sec and dk.get("mid") == mid and rows[pid].get("title") == title and dk.get("section") == secw.get(sec) and
                    dk.get("origin") == "machine" and (dk.get("t_mm") == secT.get(sec) if secw.get(sec) == "shell" else dk.get("t_mm") is None)):
                bad.append(pid)
        check("R-1 PID %d 줄 — secid · mid · title · section · t_mm · origin 이 덱 카드와 같다" % len(partc), ok and not bad, (sorted(rows), bad))
        check("R-1 PID 맨 위 칸은 pid · title · deck 셋", bool(r.get("parts")) and all(sorted(p) == ["deck", "pid", "title"] for p in r.get("parts", [])),
              [sorted(p) for p in r.get("parts", [])[:1]])

        print("R-2 · R-3 인클루드")
        d2 = os.path.join(d, "inc")
        os.makedirs(os.path.join(d2, "sub"))
        with open(os.path.join(d2, "sub", "b.k"), "w") as f:
            f.write("\n".join(small([(2, 1, 1, "INC_PART")], node0=101, elem0=11)) + "\n*END\n")
        with open(os.path.join(d2, "main.k"), "w") as f:
            f.write("\n".join(["*KEYWORD"] + small([(1, 1, 1, "MAIN_PART")]) +
                              ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3),
                               "*INCLUDE", "sub/b.k", "*END"]) + "\n")
        rc, j, out = meta(binary, d, "inc/main.k")   # 주 덱을 하위 폴더 경로로 — relpath 는 주 덱 폴더 기준(연 경로가 아니다)
        r = j.get("modeling_recipe") or {}
        want = fingerprint("main.k", sha(os.path.join(d2, "main.k")), [("sub/b.k", sha(os.path.join(d2, "sub", "b.k")))])
        check("R-2 deck_sha256 = 인클루드까지 든 닫힘 지문", rc == 0 and r.get("deck_sha256") == want, (r.get("deck_sha256"), want))
        check("R-2 인클루드 안 파트(PID 2)도 줄이 있다", {p["pid"] for p in r.get("parts", [])} == {1, 2}, [p["pid"] for p in r.get("parts", [])])
        d3 = os.path.join(d, "miss")
        os.makedirs(d3)
        with open(os.path.join(d3, "main.k"), "w") as f:
            f.write("\n".join(["*KEYWORD"] + small([(1, 1, 1, "MAIN_PART")]) + ["*INCLUDE", "nowhere.k", "*END"]) + "\n")
        rc, j, out = meta(binary, d3, "main.k")
        r = j.get("modeling_recipe") or {}
        check("R-3 못 찾는 인클루드 — deck_sha256 null · modeling_recipe 는 낸다", "modeling_recipe" in j and r.get("deck_sha256") is None and r.get("parts"), (rc, r.get("deck_sha256")))

        print("R-4 · R-5 · R-6 제목 · 접촉")
        d4 = os.path.join(d, "t")
        os.makedirs(d4)
        L = ["*KEYWORD"] + small([(1, 1, 1, ""), (2, 1, 1, "TITLE_PLACEHOLDER")]) + [
            "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3),
            "*SET_PART_LIST", "%10d" % 50, "%10d%10d" % (1, 2),
            "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "%10d" % 9 + "pair", "%10d%10d%10d%10d" % (50, 2, 2, 3), "", "", "*END"]
        raw = ("\n".join(L) + "\n").encode("utf-8").replace(b"TITLE_PLACEHOLDER", "판".encode("cp949") + b"_A")
        open(os.path.join(d4, "t.k"), "wb").write(raw)
        rc, j, out = meta(binary, d4, "t.k")
        r = j.get("modeling_recipe") or {}
        rows = {p["pid"]: p for p in r.get("parts", [])}
        check("R-4 빈 제목 *PART — 줄 · MID 1 · 빈 제목", rows.get(1, {}).get("deck", {}).get("mid") == 1 and rows.get(1, {}).get("title") == "", rows.get(1))
        ptitle = {p["pid"]: p.get("title") for p in j.get("parts", [])}
        check("R-5 cp949 제목 — JSON 유효 · modeling_recipe 제목 = parts[] 제목(latin-1 꼴)", rc == 0 and rows.get(2, {}).get("title") == ptitle.get(2) and
              ptitle.get(2, "").encode("latin-1").decode("cp949") == "판_A", (rows.get(2, {}).get("title"), ptitle.get(2)))
        c1 = rows.get(1, {}).get("deck", {}).get("contacts", [])
        check("R-6 파트 세트 SURFA — id 9 · slave · part_set · set 50 · type 에 _ID 없음",
              {"id": 9, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "side": "slave", "via": "part_set", "set": 50} in c1, c1)
        c2 = rows.get(2, {}).get("deck", {}).get("contacts", [])
        check("R-6 PID SURFB — master · part · set null", {"id": 9, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "side": "master", "via": "part", "set": None} in c2, c2)

        print("R-7 ~ R-13 검토 D11 · D15 · 시험 구멍(M8 · M9 · M10)")
        SEC = ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3),
               "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (2, 7.85e-9, 2.1e5, 0.3)]

        def run_deck(name, lines):
            dd = os.path.join(d, name)
            os.makedirs(dd)
            with open(os.path.join(dd, "x.k"), "w", encoding="utf-8") as f:
                f.write("\n".join(["*KEYWORD"] + lines + ["*END"]) + "\n")
            rc_, j_, out_ = meta(binary, dd, "x.k")
            r_ = j_.get("modeling_recipe") or {}
            return rc_, j_, r_, {p_["pid"]: p_ for p_ in r_.get("parts", [])}

        def no_part_cards(L):   # small() 의 *PART 셋 줄을 뺀다(변형 · 떠돌이 줄을 손으로 적는다)
            out_, k = [], 0
            while k < len(L):
                if L[k] == "*PART":
                    k += 3
                    continue
                out_.append(L[k])
                k += 1
            return out_

        cons = ["*SET_NODE_LIST", "%10d" % 7, "%10d%10d" % (1, 9),
                "*CONSTRAINED_NODE_SET", "%10d%10d" % (7, 7), "*CONSTRAINED_LINEAR_GLOBAL", "%10d" % 1, "%10d" % 2, "%10d%10d%10.3f" % (1, 1, 1.0),
                "%10d%10d%10.3f" % (9, 1, -1.0), "*CONSTRAINED_SPR2", "%10d%10d" % (1, 2), "*CONSTRAINED_SHELL_IN_SOLID", "%10d%10d%10d%10d" % (1, 2, 1, 1),
                "*CONSTRAINED_LAGRANGE_IN_SOLID", "%10d%10d%10d%10d" % (1, 2, 1, 1)]
        rc, j, r, rows = run_deck("cons", small([(1, 1, 1, "A"), (2, 1, 1, "B")]) + SEC + cons)
        got = {u["keyword"] for u in r.get("deck", {}).get("unresolved", []) if u.get("what") == "connection"}
        want = {"*CONSTRAINED_NODE_SET", "*CONSTRAINED_LINEAR_GLOBAL", "*CONSTRAINED_SPR2", "*CONSTRAINED_SHELL_IN_SOLID", "*CONSTRAINED_LAGRANGE_IN_SOLID"}
        check("R-7 아는 꼴 밖의 *CONSTRAINED_* 다섯 — deck.unresolved 에 connection 으로(검토 D11)", rc == 0 and want <= got, sorted(got))
        cts = ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", "%10d%10d%10d%10d" % (1, 2, 3, 3), "", "",
               "*CONTACT_TIED_SURFACE_TO_SURFACE_ID", "%10d" % 1 + "tie", "%10d%10d%10d%10d" % (1, 2, 3, 3), "", ""]
        rc, j, r, rows = run_deck("ids", small([(1, 1, 1, "A"), (2, 1, 1, "B")]) + SEC + cts)
        ids = sorted({c["id"] for c in rows.get(1, {}).get("deck", {}).get("contacts", [])})
        check("R-8 CID 없는 접촉은 가장 큰 CID 뒤 번호(덱 차례 1 · _ID CID 1 → 2 · 1 — 부딪히지 않는다 · 검토 D15)", rc == 0 and ids == [1, 2], ids)
        pc_ = ["*PART_CONTACT", "A", "%10d%10d%10d" % (1, 1, 1), "%10.3f%10.3f" % (0.1, 0.1), "B", "%10d%10d%10d" % (2, 1, 2), "%10.3f%10.3f" % (0.2, 0.2)]
        rc, j, r, rows = run_deck("pcontact", no_part_cards(small([(1, 1, 1, "A"), (2, 1, 2, "B")])) + pc_ + SEC)
        check("R-9 *PART_CONTACT 한 블록의 두 파트 — 둘 다 카드(MID 1 · 2 · 제목 A · B · no_part_card 없음 · 검토 D15)",
              rows.get(1, {}).get("deck", {}).get("mid") == 1 and rows.get(2, {}).get("deck", {}).get("mid") == 2 and rows.get(2, {}).get("title") == "B" and
              "no_part_card" not in json.dumps(r.get("parts")), [(p_["pid"], p_["title"], p_["deck"].get("mid"), p_["deck"].get("null_why")) for p_ in r.get("parts", [])])
        stray = ["*PART", "named", "%10d%10d%10d" % (1, 1, 1), "", "second", "%10d%10d%10d" % (2, 1, 2)]
        rc, j, r, rows = run_deck("stray", no_part_cards(small([(1, 1, 1, "x"), (2, 1, 2, "y")])) + stray + SEC)
        mm2 = {p_["pid"]: p_ for p_ in j.get("parts", [])}.get(2, {})
        check("R-10 카드 뒤 떠돌이 빈 줄 — 레시피 PID 2 가 리더 parts[] 와 같다(MID 2 · 빈 제목 · 검토 D15)",
              rows.get(2, {}).get("deck", {}).get("mid") == 2 and rows.get(2, {}).get("title") == "" and (mm2.get("material") or {}).get("mid") == 2 and
              mm2.get("title") == "", (rows.get(2), mm2.get("material"), mm2.get("title")))
        shell = ["*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, x, y, 0.0) for k, (x, y) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1)))] + \
                ["*ELEMENT_SHELL_THICKNESS", "%8d%8d%8d%8d%8d%8d" % (1, 1, 1, 2, 3, 4), "%16.3f%16.3f%16.3f%16.3f" % (0.7, 0.7, 0.7, 0.7),
                 "*PART", "S", "%10d%10d%10d" % (1, 1, 1), "*SECTION_SHELL", "%10d%10d" % (1, 2), "%10.3f%10.3f%10.3f%10.3f" % (1.0, 1.0, 1.0, 1.0),
                 "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3)]
        rc, j, r, rows = run_deck("ethick", shell)
        check("R-11 요소마다 두께(*ELEMENT_SHELL_THICKNESS 0.7) — t_mm null · null_why element_thickness(시험 구멍 M8)",
              rows.get(1, {}).get("deck", {}).get("t_mm") is None and rows.get(1, {}).get("deck", {}).get("null_why", {}).get("t_mm") == "element_thickness", rows.get(1))
        ex = ["*SET_PART_LIST", "%10d" % 50, "%10d" % 1, "*CONTACT_AUTOMATIC_SINGLE_SURFACE", "%10d%10d%10d%10d" % (50, 0, 6, 0), "", ""]
        rc, j, r, rows = run_deck("exempt", small([(1, 1, 1, "A"), (2, 1, 1, "B"), (3, 1, 1, "C")]) + SEC + ex)
        c1, c2 = rows.get(1, {}).get("deck", {}).get("contacts"), rows.get(2, {}).get("deck", {}).get("contacts", [])
        check("R-12 파트 세트 제외(STYP 6) — 세트의 PID 1 은 접촉이 없고 PID 2 는 via part_set_exempt(시험 구멍 M9)",
              c1 == [] and any(c.get("via") == "part_set_exempt" for c in c2), (c1, c2))
        dup = ["*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (1, 2), "*MAT_ELASTIC", "%10d%10.3g%10.3g%10.3g" % (1, 7.85e-9, 2.1e5, 0.3)]
        rc, j, r, rows = run_deck("dupsec", small([(1, 1, 1, "A")]) + dup)
        check("R-13 SECID 1 을 두 번 정의 — section null · null_why duplicate_section(시험 구멍 M10)",
              rows.get(1, {}).get("deck", {}).get("section") is None and rows.get(1, {}).get("deck", {}).get("null_why", {}).get("section") == "duplicate_section", rows.get(1))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("")
    if FAILS:
        print("FAILED %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  ✗ " + f)
        sys.exit(1)
    print("ALL PASS — %d 항" % len(OKS))


if __name__ == "__main__":
    main(os.path.abspath(sys.argv[1]))
