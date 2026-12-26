#!/usr/bin/env python3
# 멈춘 까닭이 [ERROR] 줄 하나에 드는지 — warpage 의 축 · contact 의 번호 없는 동작 · 범위 없는 detect · assemble contact 의 거절 · 재질 카드
"""**[ERROR] 줄 하나에 까닭** (2026-12-26).

왜 이 시험이 있나 — 플랫폼은 작업이 멈춘 까닭을 글머리 `[ERROR]` 줄에서 뽑는다. 아래 자리들은 그 줄이 비었거나 까닭이 다음 줄에 있거나 무엇을 적으라는 말이 없었다.

  warpage 의 모르는 `deflection_axis`      「[ERROR] Warpage validation failed:」 뿐이고 까닭은 다음 줄부터
  warpage 의 판에 누운 `deflection_axis`   「[ERROR] Unhandled error: …」
  contact 의 번호 없는 convert · modify · remove   「[ERROR] [contact] Invalid contact_index: -1」 — 무엇을 적으라는 말이 없다
  contact 의 파트를 고르지 않은 detect     단독은 빈 두 면을 견주고 rc 0, assemble 은 rc 1 에 빈 `[ERROR]` 줄
  assemble contact 의 거절(모르는 동작 · 빠진 쪽 · tiebreak 의 option)   까닭 줄 뒤에 빈 `[ERROR]` 줄이 하나 더
  offset 의 재질 카드(material_card)        「… material_card validation failed:」 뿐이고 까닭은 다음 줄부터

재는 것 — 경우마다 rc 1 · 산출 없음 · `[ERROR]` 줄이 꼭 하나 · 그 줄에 손으로 적은 까닭의 낱말이 모두 든다. 멈추지 않는 짝(번호가 맞다 · 축이 맞다)은 rc 0.

usage: test_error_reason_line.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_contact_detect_exclude import deck  # noqa: E402 — 쌓은 네 판(BASE · MID · TOP · LID)
from test_warn_tag import BUMP, dat, shells  # noqa: E402

FAILS, N = [], [0]
ASM = "base_model: m.k\noutput: o.k\noperations:\n"
ONE = "model: m.k\noutput: o.k\ncontacts:\n"
ACT = ASM + "  - type: contact\n    actions:\n"
WARP = "target_pid: 1\ndat_file: w.dat\nplane: xy\ndeflection_axis: %s\nunit: um\nmode: deform\n"
OFF = ("source_pid: 1\noffset_direction: +z\nthickness: 0.5\nnum_layers: 1\nconnection_mode: none\nelement_type: solid\n"
       "material_card: |\n  *MAT_ELASTIC\n  %10s%10s%10s%10s\n" % ("@MID@", "1.0E-9", "0.0", "0.7"))
HAD = deck().replace("*END", "*CONTACT_TIED_SURFACE_TO_SURFACE_ID\n%10d%s\n%10d%10d%10d%10d\n\n\n*END" % (5, "old", 1, 2, 3, 3))


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-104s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[-700:]))


def pad(text, n=4):
    return "".join(" " * n + l + "\n" for l in text.splitlines())


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="erl_")

    def run(cmd, text, body):
        for f in os.listdir(d):
            os.remove(os.path.join(d, f))
        for n, t in (("m.k", body), ("c.yaml", text), ("w.dat", dat(BUMP))):
            with open(os.path.join(d, n), "w", encoding="utf-8") as f:
                f.write(t)
        r = subprocess.run([b, cmd, "c.yaml"], cwd=d, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120, encoding="utf-8", errors="replace")
        return r.returncode, sorted(set(os.listdir(d)) - {"m.k", "c.yaml", "w.dat"}), r.stdout + r.stderr

    # 이름 → (명령, 설정, 덱, 까닭에 들 낱말)
    plate, four = shells(), deck()
    cases = {}
    for ax, words in (("w", ["deflection_axis", "+x, -x, +y, -y, +z, -z", "'w'"]), ("+x", ["deflection_axis", "'+x'", "plane xy"]), ("y", ["deflection_axis", "'y'", "plane xy"])):
        cases["warpage · deflection_axis: %s — 단독" % ax] = ("warpage", "model: m.k\noutput: o\n" + WARP % ax, plate, words)
        cases["warpage · deflection_axis: %s — assemble" % ax] = ("assemble", ASM + "  - type: warpage\n" + pad(WARP % ax), plate, words)
    for a in ("convert", "modify", "remove"):
        head = ONE + "  - action: %s\n    type: tied\n    friction: 0.1\n" % a
        cases["contact · %s 에 번호가 없다" % a] = ("contact", head, HAD, ["[0] %s" % a, "contact_index 가 없다", "0 부터 0 까지", "analyze"])
        cases["contact · %s 의 번호가 덱에 없다" % a] = ("contact", head + "    contact_index: 9\n", HAD, ["contact_index 9 는 덱에 없다", "0 부터 0 까지"])
        cases["contact · %s — 접촉이 없는 덱" % a] = ("contact", head + "    contact_index: 0\n", four, ["contact_index 0 는 덱에 없다", "접촉이 없다"])
    for name, keys, words in (("아무것도 없다", "", ["scope: all", "include", "slave", "master"]), ("slave 만", "slave: { pid: 1 }", ["master 의 파트"]), ("master 만", "master: { pid: 1 }", ["slave 의 파트"]),
                              ("slave + exclude", "slave: { pid: 1 }\nexclude: [LID]", ["master 의 파트"])):
        item = "action: detect\nauto_create: true\ntype: tied\n" + keys + ("\n" if keys else "")
        cases["contact · detect — %s · 단독" % name] = ("contact", ONE + "  - " + pad(item).lstrip(), four, ["detect: 찾을 파트가 없다"] + words)
        cases["contact · detect — %s · assemble" % name] = ("assemble", ACT + "      - " + pad(item, 8).lstrip(), four, ["detect: 찾을 파트가 없다"] + words)
    for name, item, words in (("모르는 동작", "action: remove", ["모르는 action 'remove'", "create, detect"]), ("한쪽이 없다", "action: create\ntype: auto\nslave: { pid: 1 }", ["create", "master", "pid"]),
                              ("tiebreak 에 option 이 없다", "action: create\ntype: tiebreak\nslave: { pid: 1 }\nmaster: { pid: 2 }", ["option"]),
                              ("detect 의 tiebreak 에 option 이 없다", "action: detect\nscope: all\nauto_create: true\ntype: tiebreak\ntolerance: 0.01", ["option"])):
        cases["assemble contact · %s" % name] = ("assemble", ACT + "      - " + pad(item, 8).lstrip(), four, words)
    cases["offset 의 재질 카드(E 0 · PR 0.7) — 단독"] = ("offset", "model: m.k\noutput: o\n" + OFF, four, ["material_card: ", "Young's modulus", "Poisson's ratio"])
    cases["offset 의 재질 카드(E 0 · PR 0.7) — assemble"] = ("assemble", ASM + "  - type: offset\n" + pad(OFF), four, ["material_card: ", "Young's modulus", "Poisson's ratio"])

    try:
        for name, (cmd, text, body, words) in cases.items():
            rc, made, out = run(cmd, text, body)
            err = [l for l in out.splitlines() if "[ERROR]" in l]
            check("★%s — rc 1 · 산출 없음 · [ERROR] 줄 하나에 까닭" % name, rc == 1 and not made and len(err) == 1 and all(w in err[0] for w in words) and "Unhandled" not in out, (rc, made, err, out[-300:]))
        for name, cmd, text, body in (("warpage · +z", "warpage", "model: m.k\noutput: o\n" + WARP % "+z", plate), ("contact · remove 0", "contact", ONE + "  - action: remove\n    contact_index: 0\n", HAD),
                                      ("contact · detect 의 짚은 쌍", "contact", ONE + "  - action: detect\n    type: tied\n    slave: { pid: 1 }\n    master: { pid: 2 }\n", four)):
            rc, made, out = run(cmd, text, body)
            check("%s — 돈다(rc 0 · [ERROR] 없음)" % name, rc == 0 and "[ERROR]" not in out, (rc, out[-300:]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
