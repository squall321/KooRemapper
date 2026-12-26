#!/usr/bin/env python3
"""`modelmeta` 가 인클루드를 **정본 규칙대로** 읽는가 — 중첩 · `_TRANSFORM` · `_PATH` · 못 읽은 이름.

왜 이 시험이 있나 (2026-10-16).

  `modelmeta` 는 인클루드를 따로 읽었다(`mm_collectLines`). **한 단계만** 따라갔고 `*INCLUDE_*` 를 전부
  맨 `*INCLUDE` 처럼 읽었다 —
    · `*INCLUDE_TRANSFORM` 파일을 **ID 오프셋 없이** 읽어 그 안의 재질·섹션을 그럴듯하게 틀린 번호로 셌다
      (이 산출은 DataHub 적재로 나간다)
    · `*INCLUDE_PATH` 의 디렉터리 이름을 파일로 열려 했다(조용히 실패)
    · 중첩 인클루드 안의 재질을 **못 봤다**
    · 못 연 파일을 말하지 않았다
  지금은 정본(`include_closure`)으로 읽고 LS-DYNA 가 읽는 차례대로 펼친다.

무엇을 보나.
  A 중첩 인클루드(주 → a.k → mat.k)의 `*MAT_ELASTIC` 카드를 찾는다(옛 판은 한 단계라 못 찾았다)
  B `*INCLUDE_TRANSFORM` 안의 재질은 **쓰지 않고**, 따라가지 않았다고 경고한다
  C `*INCLUDE_PATH` 는 탐색 경로일 뿐 — 경고하지 않는다
  D 못 읽은 인클루드는 이름으로 경고한다(rc 0)
  E ★JSON 의 닫힘 칸 `model.include_closure`(2026-12-12 · 사용자 결정 Q4 — 플랫폼 업로드 메타 meta.includes 의 정본) — 정본이 따라간
    맨 `*INCLUDE` 이름마다(읽은 차례 · 중첩 포함) name · file(주 덱 폴더 기준 · 주 덱은 "") · line · found · what · why 와
    not_followed · complete · depth_cut. E-1 규칙 사례(이름 여러 장 · ` +` 이음 · 파일마다 첫 `*END` · 들여 쓴 줄 · `*INCLUDE_PATH` ·
    못 찾음 · `_TRANSFORM` · 주 덱 `*END` 뒤) · E-2 다 읽은 중첩 · E-3 순환 · E-4 깊이 상한 · E-5 하위 폴더 · E-6 인클루드 없음 ·
    E-7 열 수 없는 파일 · E-8 주 덱이 하위 폴더(model: deck/main.k — file 은 주 덱 폴더 기준). 시작 판(69b52a1f)에서 빨강 — 칸이 없었다
  F ★JSON 은 늘 유효한 UTF-8(2026-12-14 · 11차 검토 D3) — cp949 *INCLUDE 이름 · cp949 파트 제목이 든 덱의 JSON 을 파이썬 json 이 UTF-8 로
    읽고, 비 UTF-8 글자열은 바이트 값 그대로의 \\u00XX(latin-1 꼴)라 latin-1 로 되돌리면 cp949 로 다시 읽힌다(「한글」). UTF-8 글자열은 그대로.
    예전엔 바이트를 그대로 실어 UTF-8 로 못 읽었다(플랫폼이 modelmeta 를 통째로 잃었다)
  G ★제 `*KEYWORD` 로 폭이 주 덱과 다른 인클루드(LONG · I10 · 표준, 2026-12-26) — JSON 전체(파트 · 재질 · 접촉 · 하중)가 같은 내용을 주 덱의 폭으로 적은 것과 같다. 예전엔 LONG 인클루드를
    주 덱의 폭으로 읽어 제목이 비고 MID 가 0 이고 질량을 몰랐다(rc 0). 같은 닫힘을 읽는 decktables · surfmesh · surfview · stackdiagram 도 같이 본다

usage: test_modelmeta_includes.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail)[:300]))
    print("  %-62s %s" % (name, "OK" if cond else "FAIL"))
    return cond


MESH = """*KEYWORD
*PART
plate
         1         1         7
*SECTION_SOLID
         1         1
*NODE
       1       0.0       0.0       0.0
       2       1.0       0.0       0.0
       3       1.0       1.0       0.0
       4       0.0       1.0       0.0
       5       0.0       0.0       1.0
       6       1.0       0.0       1.0
       7       1.0       1.0       1.0
       8       0.0       1.0       1.0
*ELEMENT_SOLID
       1       1       1       2       3       4       5       6       7       8
"""
MAT7 = "*KEYWORD\n*MAT_ELASTIC\n         7    7.8E-9  123456.0       0.3\n*END\n"


def run(binary, d, main_tail, files):
    open(os.path.join(d, "main.k"), "w", encoding="utf-8").write(MESH + main_tail + "*END\n")
    for name, body in files.items():
        p = os.path.join(d, name)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "w", encoding="utf-8").write(body)
    open(os.path.join(d, "m.yaml"), "w", encoding="utf-8").write("model: main.k\noutput: o\n")
    r = subprocess.run([binary, "modelmeta", "m.yaml"], cwd=d, capture_output=True, text=True,
                       timeout=120, encoding="utf-8", errors="replace")
    p = os.path.join(d, "o_modelmeta.json")
    j = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
    return r.returncode, j, r.stdout + r.stderr


def kfile_kw(j):
    """파트 재질의 **키워드** — 펼친 줄(`mm_scanMatCards`)에서 온다. 이 시험이 보는 것은 이것이다.

    ⚠ 재질 **값**(E·nu·rho)은 여기서 보지 않는다. 그 값은 `KFileReader` 의 메시에서 오는데
    (`modelmeta.cpp:775-781`) 그 리더는 **주 덱만** 읽는다 — 인클루드 안 재질은 옛 판도 새 판도
    키워드만 있고 값은 없다. 이번 변경과 무관한 기존 한계라 장부에 따로 올렸다.
    """
    try:
        return ((j["parts"][0]["material"] or {}).get("kfile") or {}).get("keyword")
    except (KeyError, IndexError, TypeError):
        return None


EMPTY = "*KEYWORD\n*END\n"


def sized(width, pid, z, tail=""):
    """입방체 하나짜리 덱 — width 8(표준) · 10(I10=Y) · 20(LONG=Y). 번호는 pid * 100 부터"""
    card = 20 if width == 20 else 10
    assert all(len(str(x)) <= 10 for x in (pid + 4, 1000.0 * pid, 9810.0 + pid))   # 10 칸을 넘는 글자는 카드를 민다
    c = lambda *v: "".join(str(x).rjust(card) for x in v) + "\n"
    xyz = [(x, y, z + k) for k in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
    ids = [pid * 100 + i for i in range(8)]
    return ("*KEYWORD%s\n*NODE\n" % {8: "", 10: " I10=Y", 20: " LONG=Y"}[width] +
            "".join(str(n).rjust(width) + "".join(("%.4f" % v).rjust(20 if width == 20 else 16) for v in p) + "\n" for n, p in zip(ids, xyz)) +
            "*ELEMENT_SOLID\n" + "".join(str(v).rjust(width) for v in (pid, pid, *ids)) + "\n*PART\npart%d\n" % pid + c(pid, pid + 2, pid + 4) + "*SECTION_SOLID\n" + c(pid + 2, 1) +
            "*MAT_ELASTIC\n" + c(pid + 4, "2.5E-9", 1000.0 * pid, 0.25) +
            "*DEFINE_CURVE\n" + c(pid, 0, 1.0, 1.0) + ("0.0".rjust(20) + "1.0".rjust(20) + "\n") + ("1.0".rjust(20) + "2.0".rjust(20) + "\n") +
            "*LOAD_BODY_Z\n" + c(pid, 9810.0 + pid) +
            "*CONTACT_AUTOMATIC_SINGLE_SURFACE\n" + c(0, 0, 0, 0) + c("0.%d" % pid, 0.05) + c(1.0, 1.0) + tail + "*END\n")


def width_ops(binary):
    """같은 닫힘을 읽는 op 의 산출도 폭에 흔들리지 않는다 — 덱의 표 · 겉면 · 그림"""
    for op in ("decktables", "surfmesh", "surfview", "stackdiagram"):
        got = {}
        for main, inc in ((8, 8), (8, 20), (10, 10), (10, 20), (20, 20), (20, 8), (20, 10)):
            d = tempfile.mkdtemp(prefix="mmo_")
            try:
                for name, text in (("main.k", sized(main, 1, 0, "*INCLUDE\npart.k\n")), ("part.k", sized(inc, 7, 5)), ("c.yaml", "model: main.k\noutput: o\n")):
                    open(os.path.join(d, name), "w", encoding="utf-8").write(text)
                r = subprocess.run([binary, op, "c.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
                files = {f: re.sub(r'"\w*sha256": ?"[0-9a-f]+"', "", open(os.path.join(d, f), encoding="utf-8", errors="replace").read())
                         for f in sorted(os.listdir(d)) if f not in ("main.k", "part.k", "c.yaml")}
                got[main, inc] = (r.returncode, files)
            finally:
                shutil.rmtree(d, ignore_errors=True)
        bad = [k for k in got if got[k] != got[k[0], k[0]]]
        check("G ★%s — 폭이 섞인 네 덱의 산출이 한 폭의 덱과 같다" % op, got[8, 8][0] == 0 and got[8, 8][1] and not bad, (bad, got[8, 8][0]))


def width_cases(binary):
    print("[G 폭이 다른 인클루드]")
    for main in (8, 10, 20):
        got = {}
        for inc in (8, 10, 20):
            d = tempfile.mkdtemp(prefix="mmw_")
            try:
                for name, text in (("main.k", sized(main, 1, 0, "*INCLUDE\npart.k\n")), ("part.k", sized(inc, 7, 5)), ("m.yaml", "model: main.k\noutput: o\n")):
                    open(os.path.join(d, name), "w", encoding="utf-8").write(text)
                r = subprocess.run([binary, "modelmeta", "m.yaml"], cwd=d, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
                j = json.load(open(os.path.join(d, "o_modelmeta.json"), encoding="utf-8")) if r.returncode == 0 else {}
                text = re.sub(r'"\w*sha256": "[0-9a-f]+"', "", json.dumps(j, sort_keys=True, ensure_ascii=False))   # 지문은 바이트가 다르니 갈린다
                got[inc] = (r.returncode, j.get("parts"), text)
            finally:
                shutil.rmtree(d, ignore_errors=True)
        same = got[main]
        ok = same[0] == 0 and [(p["pid"], p["title"], round(p["mass"] / 2.5e-9, 6)) for p in same[1]] == [(1, "part1", 1), (7, "part7", 1)]
        check("G 전제 — 주 덱과 폭이 같은(%d 칸) 인클루드의 두 파트" % main, ok, same)
        for inc in (8, 10, 20):
            if inc != main:
                at = next((i for i, (a, b) in enumerate(zip(got[inc][2], same[2])) if a != b), 0)
                check("G ★주 덱 %d 칸 · 인클루드 %d 칸 — JSON 이 같다" % (main, inc), got[inc] == same, (got[inc][0], got[inc][2][max(0, at - 90):at + 60], same[2][max(0, at - 90):at + 60]))


def closure_of(binary, files, model="main.k"):
    """files{상대 경로: 내용} 를 새 폴더에 쓰고 model(기본 main.k)의 modelmeta 를 돌려 (rc, include_closure, 콘솔)."""
    d = tempfile.mkdtemp(prefix="mmc_")
    try:
        for name, body in files.items():
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "w", encoding="utf-8", newline="\n").write(body)
        if "_chmod" in files:
            os.chmod(os.path.join(d, files["_chmod"].strip()), 0)
        open(os.path.join(d, "m.yaml"), "w", encoding="utf-8").write("model: %s\noutput: o\ndetect: false\n" % model)
        r = subprocess.run([binary, "modelmeta", "m.yaml"], cwd=d, capture_output=True, text=True,
                           timeout=120, encoding="utf-8", errors="replace")
        p = os.path.join(d, "o_modelmeta.json")
        j = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else None
        return r.returncode, ((j or {}).get("model") or {}).get("include_closure"), r.stdout + r.stderr
    finally:
        shutil.rmtree(d, ignore_errors=True)


def nm(c):
    return [(n["name"], n["file"], n["line"], n["found"], n["what"], n["why"]) for n in (c or {}).get("names", [])]


def closure_cases(binary):
    print("[E 닫힘 칸 include_closure]")
    rule = {
        "main.k": "*KEYWORD\n*INCLUDE_PATH\nincdir\n*INCLUDE\na.k\nb.k\n*INCLUDE\nlong_name_part1 +\n_part2.k\n"
                  "*COMMENT\n  *INCLUDE\nindented.k\n"
                  "*INCLUDE_TRANSFORM\nt.k\n         0         0         0         0         0         0         0         0\n"
                  "*INCLUDE\nmissing.k\n*INCLUDE\ninpath.k\n" + MESH + "*END\n*INCLUDE\nafterend.k\n",
        "a.k": "*KEYWORD\n*INCLUDE\nnested.k\n*END\n*INCLUDE\nafter_a_end.k\n",
        "incdir/inpath.k": EMPTY,
    }
    for n in ("b.k", "nested.k", "t.k", "long_name_part1_part2.k", "afterend.k", "after_a_end.k", "indented.k"):
        rule[n] = EMPTY
    rc, c, out = closure_of(binary, rule)
    check("E-1 규칙 사례 — rc 0 · 칸이 있다", rc == 0 and c is not None, out[-300:])
    check("E-1 이름 · 적힌 파일 · 줄 · 찾음 · 까닭(읽은 차례 · 중첩 · 이음 · 첫 *END · 1열 · *INCLUDE_PATH)", nm(c) == [
        ("a.k", "", 5, True, "followed", None), ("nested.k", "a.k", 3, True, "followed", None),
        ("b.k", "", 6, True, "followed", None), ("long_name_part1_part2.k", "", 8, True, "followed", None),
        ("missing.k", "", 17, False, "unresolved", "없다"), ("inpath.k", "", 19, True, "followed", None)], nm(c))
    check("E-1 따라가지 않은 카드 · complete false",
          (c or {}).get("not_followed") == [{"keyword": "*INCLUDE_TRANSFORM", "name": "t.k", "file": "", "line": 13}]
          and (c or {}).get("complete") is False and (c or {}).get("depth_cut") is False, c)
    rc, c, out = closure_of(binary, {"main.k": MESH + "*INCLUDE\na.k\n*END\n", "a.k": "*KEYWORD\n*INCLUDE\nmat.k\n*END\n",
                                     "mat.k": MAT7})
    check("E-2 다 읽은 중첩 — complete true · mat.k 는 a.k 에 적혔다", rc == 0 and nm(c) == [
        ("a.k", "", len(MESH.splitlines()) + 2, True, "followed", None), ("mat.k", "a.k", 3, True, "followed", None)]
          and c.get("complete") is True and c.get("not_followed") == [], (rc, c))
    rc, c, out = closure_of(binary, {"main.k": MESH + "*INCLUDE\na.k\n*END\n", "a.k": "*KEYWORD\n*INCLUDE\na.k\n*END\n"})
    check("E-3 순환 — 둘째는 cycle(찾음 · 한 번만 읽는다)", rc == 0 and [x[:2] + x[3:5] for x in nm(c)] == [
        ("a.k", "", True, "followed"), ("a.k", "a.k", True, "cycle")] and c.get("complete") is True, (rc, c))
    chain = {"main.k": MESH + "*INCLUDE\nd1.k\n*END\n"}
    for k in range(1, 18):
        chain["d%d.k" % k] = "*KEYWORD\n*INCLUDE\nd%d.k\n*END\n" % (k + 1) if k < 17 else EMPTY
    rc, c, out = closure_of(binary, chain)
    check("E-4 깊이 상한 — 열일곱째 이름은 depth_cut · depth_cut true · complete false",
          rc == 0 and len(nm(c)) == 17 and nm(c)[-1][:5] == ("d17.k", "d16.k", 3, True, "depth_cut")
          and c.get("depth_cut") is True and c.get("complete") is False, (rc, nm(c)[-2:] if c else c))
    rc, c, out = closure_of(binary, {"main.k": MESH + "*INCLUDE\nsub/x.k\n*END\n", "sub/x.k": "*KEYWORD\n*INCLUDE\ny.k\n*END\n",
                                     "y.k": EMPTY})
    check("E-5 하위 폴더 — 적힌 파일은 주 덱 폴더 기준(sub/x.k) · y.k 는 주 덱 폴더에서 찾는다",
          rc == 0 and [x[:2] + x[3:4] for x in nm(c)] == [("sub/x.k", "", True), ("y.k", "sub/x.k", True)], (rc, c))
    rc, c, out = closure_of(binary, {"main.k": MESH + "*END\n"})
    check("E-6 인클루드 없음 — 빈 목록 · complete true",
          rc == 0 and c == {"complete": True, "depth_cut": False, "names": [], "not_followed": []}, (rc, c))
    if os.geteuid() != 0:
        rc, c, out = closure_of(binary, {"main.k": MESH + "*INCLUDE\nlocked.k\n*END\n", "locked.k": EMPTY, "_chmod": "locked.k"})
        check("E-7 열 수 없는 파일 — found false · why 「열 수 없다」",
              rc == 0 and [x[3:] for x in nm(c)] == [(False, "unresolved", "열 수 없다")], (rc, c))
    rc, c, out = closure_of(binary, {"deck/main.k": MESH + "*INCLUDE\na.k\n*END\n", "deck/a.k": "*KEYWORD\n*INCLUDE\nsub/b.k\n*END\n",
                                     "deck/sub/b.k": EMPTY}, model="deck/main.k")
    check("E-8 주 덱이 하위 폴더 — file 은 주 덱 폴더 기준(주 덱 \"\" · a.k)",
          rc == 0 and [x[:2] + x[3:4] for x in nm(c)] == [("a.k", "", True), ("sub/b.k", "a.k", True)], (rc, c))


def utf8_cases(binary):
    print("[F JSON 은 늘 유효한 UTF-8]")
    d = tempfile.mkdtemp(prefix="mmu_")
    try:
        cp = "한글.k".encode("cp949")
        u8 = "부품.k".encode("utf-8")
        with open(os.path.join(d.encode(), cp), "wb") as f:
            f.write(b"*KEYWORD\n*END\n")
        with open(os.path.join(d.encode(), u8), "wb") as f:
            f.write(b"*KEYWORD\n*END\n")
        main = (MESH.replace("plate", "PLATE").encode("utf-8").replace(b"PLATE", "판재 제목".encode("cp949"))
                + b"*INCLUDE\n" + cp + b"\n*INCLUDE\n" + u8 + b"\n*END\n")
        with open(os.path.join(d, "main.k"), "wb") as f:
            f.write(main)
        open(os.path.join(d, "m.yaml"), "w", encoding="utf-8").write("model: main.k\noutput: o\ndetect: false\n")
        r = subprocess.run([binary, "modelmeta", "m.yaml"], cwd=d, capture_output=True, timeout=120)
        raw = open(os.path.join(d, "o_modelmeta.json"), "rb").read() if os.path.exists(os.path.join(d, "o_modelmeta.json")) else b""
        try:
            j = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as e:
            j = None
            err = "%s %s" % (type(e).__name__, str(e)[:80])
        if not check("F-1 cp949 인클루드 이름 · 파트 제목 덱 — rc 0 · JSON 이 UTF-8 로 읽힌다", r.returncode == 0 and j is not None,
                     (r.returncode, raw[:0] if j else err)):
            return
        names = [n["name"] for n in j["model"]["include_closure"]["names"]]
        back = []
        for n in names:
            try:
                back.append(n.encode("latin-1").decode("cp949"))
            except (UnicodeEncodeError, UnicodeDecodeError):
                back.append(n)
        check("F-2 cp949 이름은 latin-1 꼴 — 되돌리면 「한글.k」 · 찾음", "한글.k" in back and all(x["found"] for x in j["model"]["include_closure"]["names"]),
              (names, back))
        check("F-3 UTF-8 이름은 그대로 「부품.k」", "부품.k" in names, names)
        titles = [p.get("title") for p in j.get("parts", [])]
        tb = []
        for t in titles:
            try:
                tb.append((t or "").encode("latin-1").decode("cp949"))
            except (UnicodeEncodeError, UnicodeDecodeError):
                tb.append(t)
        check("F-4 cp949 파트 제목도 latin-1 꼴 — 되돌리면 「판재 제목」", "판재 제목" in tb, (titles, tb))
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    cases = [
        ("A 중첩 인클루드의 재질", "*INCLUDE\na.k\n",
         {"a.k": "*KEYWORD\n*INCLUDE\nmat.k\n*END\n", "mat.k": MAT7}),
        ("B *INCLUDE_TRANSFORM", "*INCLUDE_TRANSFORM\nt.k\n         0         0         0         0\n",
         {"t.k": MAT7}),
        ("C *INCLUDE_PATH", "*INCLUDE_PATH\nlibdir\n*INCLUDE\nmat.k\n", {"libdir/mat.k": MAT7}),
        ("D 못 읽은 인클루드", "*INCLUDE\ngone.k\n", {}),
    ]
    for label, tail, files in cases:
        print("[%s]" % label)
        d = tempfile.mkdtemp(prefix="mmi_")
        try:
            rc, j, out = run(binary, d, tail, files)
            if not check("%s — rc 0 · JSON" % label, rc == 0 and j is not None, out[-300:]):
                continue
            kw = kfile_kw(j)
            if label.startswith("A"):
                check("A 중첩 인클루드의 재질 카드를 찾았다", kw == "*MAT_ELASTIC", kw)
                check("A 경고가 없다", "못 본 인클루드" not in out, out[-200:])
            elif label.startswith("B"):
                check("B 오프셋 모르는 파일의 재질 카드를 쓰지 않는다", kw is None, kw)
                check("B 따라가지 않았다고 경고한다",
                      "못 본 인클루드" in out and "*INCLUDE_TRANSFORM" in out, out[-300:])
            elif label.startswith("C"):
                check("C 탐색 경로에서 재질 카드를 찾았다", kw == "*MAT_ELASTIC", kw)
                check("C 경로를 파일로 다루지 않는다(경고 없음)", "못 본 인클루드" not in out, out[-300:])
            elif label.startswith("D"):
                check("D 못 읽은 이름을 경고한다", "못 본 인클루드" in out and "gone.k" in out, out[-300:])
        finally:
            shutil.rmtree(d, ignore_errors=True)

    closure_cases(binary)
    utf8_cases(binary)
    width_cases(binary)
    width_ops(binary)

    print()
    if FAILS:
        print("FAIL %d  (OK %d)" % (len(FAILS), len(OKS)))
        for f in FAILS:
            print("  - " + f)
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
