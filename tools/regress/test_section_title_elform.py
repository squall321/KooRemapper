#!/usr/bin/env python3
# elform · convert 가 `_TITLE` 섹션 · 한 블록에 쌓인 섹션 묶음의 ELFORM 을 바른 카드에서 바꾸는지 보는 회귀 시험(2026-12-04 · F1)
"""섹션 ELFORM 고쳐 쓰기 — `_TITLE` 의 제목 줄을 건너 바른 카드를(사용자 결정 2026-12-04 「열셋 모두 고친다」 F1).

왜 이 시험이 있나.

  elform · convert(hex20 · tet10 · quad8 · tria6)는 대상 파트의 섹션 ELFORM 을 덱 쓰기에서 고쳐 쓴다. 예전 쓰기는 맨 *SECTION_SOLID ·
  *SECTION_SHELL 블록의 첫 데이터 줄만 보아 `*SECTION_SOLID_TITLE` · `*SECTION_SHELL_TITLE`(말뭉치 177 · 27 덱)의 ELFORM 을 그대로 두고
  「ELFORM -> 23」 · 「changed to 2」 라고 말했다(rc 0). hex20 은 8 절점 ELFORM(-1 …)의 섹션에 20 절점 두 줄 카드를 써 LS-DYNA 가 둘째
  줄을 다음 요소로 읽는 깨진 덱이 됐다(/data TET4TOTET10 연구 덱 여섯). 한 블록에 쌓인 둘째 묶음 · 콤마(자유 형식) Card 1 도 같은 자리다.

무엇을 보나(덱 — 육면체 파트 1 · 2 · 4 · 5 · 셸 파트 3).
  T-1 ★elform 2(파트 1 · `_TITLE`) — SECID 1 의 Card 1 ELFORM 이 2 · 제목 줄 그대로 · 다른 섹션 그대로
  T-2 ★convert hex20(파트 1) — SECID 1 ELFORM 23 · 20 절점 카드 · 되읽기 info --strict rc 0(예전엔 ELFORM 1 에 20 절점 카드 — 깨진 덱)
  T-3 ★convert quad8(파트 3 · *SECTION_SHELL_TITLE) — SECID 3 ELFORM 23 · 두께 카드 그대로 · info --strict rc 0
  T-4 ★쌓인 묶음 — *SECTION_SOLID_TITLE 한 블록의 둘째 묶음(SECID 5 · 파트 5)만 바뀐다(첫 묶음 SECID 2 그대로)
  T-5 ★콤마 Card 1(`4,1`) — elform 2 가 둘째 칸만 바꾼다(`4,2` — 예전엔 10 칸 자리에 덮어써 줄이 깨졌다)
  T-6 ★TET4TOTET10 연구 덱 꼴 — *SECTION_SOLID_TITLE ELFORM -1 육면체 + `_TET4TOTET10` 사면체 파트 덱의 hex20 이 육면체 섹션을 23 으로 ·
      info --strict rc 0
  T-7 ★20 칸 블록(`*SECTION_SOLID_TITLE+`) — elform 2 가 둘째 20 칸에(예전 쓰기의 LONG 규칙 그대로)

usage: test_section_title_elform.py <KooRemapper 바이너리>
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def write(path, text):
    with open(path, "w", newline="\n") as f:
        f.write(text)


def read(path):
    return open(path, encoding="utf-8", errors="replace").read()


def hexnodes(base, x0):
    """x0 에서 1 칸 육면체 하나의 절점 여덟(번호 base+1 …)."""
    pts = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
    return ["%8d%16.6f%16.6f%16.6f" % (base + k + 1, x0 + p[0], p[1], p[2]) for k, p in enumerate(pts)]


def deck_main():
    n = []
    for k, x0 in enumerate((0.0, 2.0, 6.0, 8.0)):
        n += hexnodes(100 * (k + 1), x0)
    n += ["%8d%16.6f%16.6f%16.6f" % (500 + k + 1, 4.0 + p[0], p[1], 0.0) for k, p in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)])]
    e = lambda eid, pid, b: "%8d%8d" % (eid, pid) + "".join("%8d" % (b + k + 1) for k in range(8))
    return "\n".join([
        "*KEYWORD", "*NODE"] + n + [
        "*PART", "plate", "         1         1         1",
        "*PART", "block", "         2         2         1",
        "*PART", "skin", "         3         3         1",
        "*PART", "comma", "         4         4         1",
        "*PART", "second set", "         5         5         1",
        "*SECTION_SOLID_TITLE", "Hex plate", "$#   secid    elform       aet", "         1         1",
        "*SECTION_SOLID_TITLE", "first set", "         2         1", "second set", "         5         1",
        "*SECTION_SHELL_TITLE", "Skin", "$#   secid    elform      shrf       nip", "         3         2       1.0         2",
        "$#      t1        t2        t3        t4", "       0.5       0.5       0.5       0.5",
        "*SECTION_SOLID", "4,1",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID", e(1, 1, 100), e(2, 2, 200), e(4, 4, 300), e(5, 5, 400),
        "*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (3, 3, 501, 502, 503, 504),
        "*END", ""])


def deck_tet4totet10():
    n = hexnodes(0, 0.0)
    n += ["%8d%16.6f%16.6f%16.6f" % (20 + k + 1, 3.0 + p[0], p[1], p[2]) for k, p in enumerate([(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)])]
    return "\n".join([
        "*KEYWORD", "*NODE"] + n + [
        "*SECTION_SOLID_TITLE", "Hex8_Plate", "$    SECID    ELFORM       AET", "         1        -1",
        "*SECTION_SOLID_TITLE", "Tet10_Composite", "$    SECID    ELFORM       AET", "         2        17",
        "*PART", "Aluminum_Plate", "         1         1         1",
        "*PART", "Rubber_Block", "         2         2         1",
        "*MAT_ELASTIC", "         1    7.8e-9  210000.0       0.3",
        "*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % (k + 1) for k in range(8)),
        "*ELEMENT_SOLID_TET4TOTET10", "%8d%8d" % (2, 2), "%8d%8d%8d%8d%8d%8d%8d%8d" % (21, 22, 23, 24, 24, 24, 24, 24),
        "*END", ""])


def section_cards(text):
    """섹션 키워드 블록마다 (키워드, 데이터 줄(주석 뺌))."""
    out, kw, rows = [], None, []
    for l in text.split("\n"):
        if l.startswith("*"):
            if kw and kw.startswith("*SECTION"):
                out.append((kw, rows))
            kw, rows = l.split()[0].upper(), []
        elif not l.startswith("$") and kw:
            rows.append(l)
    return out


def elform_of(text, secid):
    """SECID 의 Card 1 ELFORM(글) — _TITLE 이면 제목 줄 다음 · 쌓인 묶음도."""
    for kw, rows in section_cards(text):
        title = kw.endswith("_TITLE")
        step = (2 if title else 1) + (1 if kw.startswith("*SECTION_SHELL") else 0)
        for a in range(0, len(rows), step):
            card = rows[a + (1 if title else 0)] if a + (1 if title else 0) < len(rows) else ""
            if "," in card:
                f = card.split(",")
            else:
                f = [card[k:k + 10] for k in range(0, len(card), 10)]
            if f and f[0].strip() == str(secid):
                return f[1].strip() if len(f) > 1 else ""
    return None


def strict(binary, d, f):
    rc, out = run(binary, d, "info", f, "--strict")
    return rc, out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="sec_title_")
    try:
        write(os.path.join(d, "m.k"), deck_main())
        write(os.path.join(d, "t.k"), deck_tet4totet10())

        print("[T-1] elform 2 — `_TITLE` 섹션")
        write(os.path.join(d, "e1.yaml"), "base_model: m.k\noutput: e1\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "e1.yaml")
        t = read(os.path.join(d, "e1.k")) if rc == 0 else ""
        check("T-1 rc 0", rc == 0, out[-300:])
        check("T-1 ★SECID 1(*SECTION_SOLID_TITLE)의 ELFORM 이 2", elform_of(t, 1) == "2", elform_of(t, 1))
        check("T-1 제목 줄 그대로 · 다른 섹션 그대로(SECID 2 · 5 · 3 · 4)", "\nHex plate\n" in t and elform_of(t, 2) == "1" and
              elform_of(t, 5) == "1" and elform_of(t, 3) == "2" and elform_of(t, 4) == "1",
              [elform_of(t, k) for k in (2, 5, 3, 4)])

        print("[T-2] convert hex20 — `_TITLE` 섹션의 육면체")
        write(os.path.join(d, "h1.yaml"), "base_model: m.k\noutput: h1\noperations:\n  - type: hex20\n    target_pid: 1\n")
        rc, out = run(binary, d, "assemble", "h1.yaml")
        t = read(os.path.join(d, "h1.k")) if rc == 0 else ""
        check("T-2 rc 0", rc == 0, out[-300:])
        check("T-2 ★SECID 1 ELFORM 23", elform_of(t, 1) == "23", elform_of(t, 1))
        rc2, o2 = strict(binary, d, "h1.k")
        check("T-2 ★되읽기 info --strict rc 0(20 절점 카드와 섹션이 맞는다)", rc2 == 0, o2[-400:])
        check("T-2 되읽기 요소 5 · 2차 육면체 하나", "Elements:" in o2 and re.search(r"Elements:\s+5\b", o2) is not None, o2[-400:])

        print("[T-3] convert quad8 — *SECTION_SHELL_TITLE")
        write(os.path.join(d, "q1.yaml"), "base_model: m.k\noutput: q1\noperations:\n  - type: quad8\n    target_pid: 3\n")
        rc, out = run(binary, d, "assemble", "q1.yaml")
        t = read(os.path.join(d, "q1.k")) if rc == 0 else ""
        check("T-3 rc 0", rc == 0, out[-300:])
        check("T-3 ★SECID 3 ELFORM 23 · 두께 카드 그대로", elform_of(t, 3) == "23" and "       0.5       0.5       0.5       0.5" in t, elform_of(t, 3))
        rc2, o2 = strict(binary, d, "q1.k")
        check("T-3 되읽기 info --strict rc 0", rc2 == 0, o2[-400:])

        print("[T-4] 한 블록에 쌓인 묶음 — 둘째 묶음만")
        write(os.path.join(d, "e5.yaml"), "base_model: m.k\noutput: e5\noperations:\n  - type: elform\n    target_pid: 5\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "e5.yaml")
        t = read(os.path.join(d, "e5.k")) if rc == 0 else ""
        check("T-4 ★SECID 5(쌓인 둘째 묶음) ELFORM 2 · SECID 2 그대로 1", rc == 0 and elform_of(t, 5) == "2" and elform_of(t, 2) == "1",
              (rc, elform_of(t, 5), elform_of(t, 2), out[-200:]))

        print("[T-5] 콤마 Card 1")
        write(os.path.join(d, "e4.yaml"), "base_model: m.k\noutput: e4\noperations:\n  - type: elform\n    target_pid: 4\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "e4.yaml")
        t = read(os.path.join(d, "e4.k")) if rc == 0 else ""
        check("T-5 ★콤마 줄 '4,1' → '4,2'(둘째 칸만)", rc == 0 and "\n4,2\n" in t, (rc, [l for l in t.split("\n") if l.startswith("4,")]))

        print("[T-6] TET4TOTET10 연구 덱 꼴 — hex20")
        write(os.path.join(d, "h6.yaml"), "base_model: t.k\noutput: h6\noperations:\n  - type: hex20\n")
        rc, out = run(binary, d, "assemble", "h6.yaml")
        t = read(os.path.join(d, "h6.k")) if rc == 0 else ""
        check("T-6 rc 0", rc == 0, out[-300:])
        check("T-6 ★육면체 섹션(SECID 1 · 예전 -1) ELFORM 23 · 사면체 섹션 그대로 17", elform_of(t, 1) == "23" and elform_of(t, 2) == "17",
              (elform_of(t, 1), elform_of(t, 2)))
        rc2, o2 = strict(binary, d, "h6.k")
        check("T-6 ★되읽기 info --strict rc 0", rc2 == 0, o2[-400:])

        print("[T-7] 20 칸 블록 — `*SECTION_SOLID_TITLE+`")
        write(os.path.join(d, "w.k"), deck_main().replace("*SECTION_SOLID_TITLE\nHex plate\n$#   secid    elform       aet\n         1         1",
                                                          "*SECTION_SOLID_TITLE+\nHex plate\n%20d%20d" % (1, 1)))
        write(os.path.join(d, "e7.yaml"), "base_model: w.k\noutput: e7\noperations:\n  - type: elform\n    target_pid: 1\n    target_elform: 2\n")
        rc, out = run(binary, d, "assemble", "e7.yaml")
        t = read(os.path.join(d, "e7.k")) if rc == 0 else ""
        check("T-7 ★20 칸 Card 1 의 둘째 칸이 2", rc == 0 and ("\n%20d%20d\n" % (1, 2)) in t,
              (rc, [l for l in t.split("\n") if l.strip().startswith("1 ")][:3], out[-200:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print()
    if FAILS:
        print("FAIL %d / %d" % (len(FAILS), len(FAILS) + len(OKS)))
        for f in FAILS:
            print("  -", f[:400])
        return 1
    print("ALL PASS — %d 항" % len(OKS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
