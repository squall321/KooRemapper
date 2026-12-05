#!/usr/bin/env python3
# restack czm · czm_auto 가 쓰는 값(czm_normal · czm_shear · drop_height)이 없거나 못 읽으면 rc 1 로 막는지 단독 · assemble 두 진입에서 재는 회귀 시험
"""restack `interface_contact: czm` · `czm_auto` 의 필요한 값(2026-12-05 · 사용자 결정 J7 (가)).

왜 이 시험이 있나.

  카탈로그 · 안내서는 czm · czm_auto 에 czm_normal · czm_shear 가, czm_auto 에 drop_height 가 「필요」 하다고 적었지만 엔진은 아무것도
  검사하지 않았다 — 없으면 접촉 카드(`*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE`)에 FS · FD 0(실패 식의 분모)과 VC 0 을 종료 코드 0 으로
  썼고, `drop_height: abc` 는 읽기 실패를 삼켜 0 이 되었다. 이제 셸 층마다(층 값이 없으면 op 값) czm_normal · czm_shear 가 0 보다 커야 하고,
  czm_auto 는 drop_height 가 0 보다 큰 수여야 한다 — 아니면 rc 1 · 산출 없음 · 층 번호와 키 이름. 단독 restack 과 assemble restack 이
  같은 자리(ModelAssembler::applyRestack)를 지난다. 셸 층 카드의 Prony 항 조건은 갈림길 J8 에 걸려 아직 짓지 않았다.

무엇을 보나.
  B-1 ★저장소 예제 b7_czm.yaml — rc 0 · 접촉 카드 여섯의 FS/FD 가 YAML 그대로(층 값 · op 값) · 점탄성 셸 경계의 VC 는 0 이 아니다
  K-1 ★czm_auto · drop_height 없음 → rc 1(drop_height) · 산출 없음
  K-2 ★czm_auto · drop_height: abc → rc 1(「수로 읽지 못했다」)
  K-3 ★czm · czm_normal · czm_shear 없음 → rc 1(층 2(셸) · 두 키)
  K-4 ★czm · op 값은 있는데 셸 층 값 czm_normal: 0 → rc 1(층 값이 op 값보다 먼저)
  K-5 다 있으면 rc 0 · VC 가 0 이 아니다(czm_auto)
  K-6 tied 는 그 키들을 안 쓴다 — 없어도 · drop_height: abc 여도 rc 0
  K-7 셸 층이 없는 czm(모두 솔리드 — 접촉 카드를 안 쓴다)은 값을 쓰지 않으니 rc 0
  (K 는 단독 · assemble 두 진입 모두)

usage: test_restack_czm_required.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
EX = os.path.normpath(os.path.join(HERE, "..", "..", "examples"))
FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-400:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def contacts(path):
    """접촉 카드마다 (FS, FD, VC) 글 — Card 2 의 1 · 2 · 4 칸(10 칸)."""
    if not os.path.exists(path):
        return None
    L = open(path, encoding="utf-8").read().split("\n")
    out = []
    for i, l in enumerate(L):
        if l.startswith("*CONTACT_TIED"):
            d = [x for x in L[i + 1:i + 8] if not x.startswith("$")]
            out.append((d[1][0:10].strip(), d[1][10:20].strip(), d[1][30:40].strip()))
    return out


ELASTIC = "*MAT_ELASTIC\n$#     mid        ro         e        pr\n    MID001  7.85E-09  2.10E+05       0.3\n"
VISCO = ("*MAT_VISCOELASTIC\n$#     mid        ro      bulk        g0        gi      beta\n"
         "    MID002 1.100E-09 8.000E+02 1.000E+02 1.000E+01 1.000E+04\n")


def card(text, pad):
    return "".join(pad + l + "\n" for l in text.rstrip("\n").split("\n"))


def yaml(way, mode, keys, shell=True, shell_extra=""):
    """restack_base.k 의 파트 1 을 세 층으로(가운데가 셸 · 점탄성) — 단독 · assemble 같은 내용."""
    pad = "          " if way == "assemble" else "        "
    li = "      " if way == "assemble" else "  "
    body = (li + "- thickness: 0.45\n" + li + "  material_card: |\n" + card(ELASTIC, pad) +
            li + "- thickness: 0.1\n" + (li + "  element_type: shell\n" + li + "  num_elements: 1\n" if shell else "") + shell_extra +
            li + "  material_card: |\n" + card(VISCO, pad) +
            li + "- thickness: 0.45\n" + li + "  material_card: |\n" + card(ELASTIC.replace("MID001", "MID003"), pad))
    head = "target_pid: 1\ndirection: auto\nelement_type: solid\ninterface_contact: %s\n%s" % (mode, keys)
    if way == "assemble":
        return ("base_model: restack_base.k\noutput: rs\noperations:\n  - type: restack\n" +
                "".join("    " + l + "\n" for l in head.rstrip("\n").split("\n")) + "    layers:\n" + body)
    return "model: restack_base.k\noutput: rs\n" + head + "layers:\n" + body


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    binary = os.path.abspath(sys.argv[1])
    top = tempfile.mkdtemp(prefix="czmreq_")
    try:
        print("[B 저장소 예제 b7_czm]")
        d = os.path.join(top, "b7")
        os.makedirs(d)
        for n in ("simplebox.yaml", "b7_czm.yaml"):
            shutil.copy(os.path.join(EX, "assemble_display", n), d)
        rc0, o0 = run(binary, d, "assemble", "simplebox.yaml")
        rc, out = run(binary, d, "assemble", "b7_czm.yaml")
        got = contacts(os.path.join(d, "b7_czm.k"))
        fsfd = [(a, b) for a, b, _ in (got or [])]
        want = [("45", "25"), ("45", "25"), ("50", "30"), ("50", "30"), ("80", "50"), ("50", "30")]
        visco_vc = [c for i, (a, b, c) in enumerate(got or []) if i != 4]
        check("B-1 ★b7_czm.yaml — rc 0 · 접촉 여섯 FS/FD 가 YAML 그대로 · 점탄성 셸 경계 VC 는 0 이 아니다(탄성 셸 BarrierPI 경계는 0)",
              rc0 == 0 and rc == 0 and fsfd == want and all(v not in ("", "0") for v in visco_vc) and got[4][2] == "0",
              (rc0, rc, got, out[-300:]))

        print("[K 필요한 값 — 단독 · assemble]")
        base = open(os.path.join(EX, "replace_test", "restack_base.k"), encoding="utf-8").read()
        full = "drop_height: 1000.0\nczm_normal: 50.0\nczm_shear: 30.0\n"
        rows = [
            ("K-1 ★czm_auto · drop_height 없음 → rc 1", "czm_auto", "czm_normal: 50.0\nczm_shear: 30.0\n", True, "", 1, ["drop_height 가 없거나 0 이하"]),
            ("K-2 ★czm_auto · drop_height: abc → rc 1(수로 못 읽음)", "czm_auto", "drop_height: abc\nczm_normal: 50.0\nczm_shear: 30.0\n", True, "", 1,
             ["drop_height 를 수로 읽지 못했다"]),
            ("K-3 ★czm · czm_normal · czm_shear 없음 → rc 1(층 2 · 두 키)", "czm", "", True, "", 1,
             ["층 2(셸) 의 czm_normal", "층 2(셸) 의 czm_shear"]),
            ("K-4 ★czm · 셸 층 czm_normal: 0(op 값 50) → rc 1", "czm", full, True, "@czm_normal: 0.0\n", 1, ["층 2(셸) 의 czm_normal"]),
            ("K-5 czm_auto · 다 있음 → rc 0 · VC 가 0 이 아니다", "czm_auto", full, True, "", 0, []),
            ("K-6 tied · 키 없음 · drop_height: abc → rc 0", "tied", "drop_height: abc\n", True, "", 0, []),
            ("K-7 czm · 셸 층 없음(모두 솔리드) · 키 없음 → rc 0(접촉 카드를 안 쓴다)", "czm", "", False, "", 0, []),
        ]
        for k, (name, mode, keys, shell, extra, want_rc, words) in enumerate(rows):
            for way in ("alone", "assemble"):
                d = os.path.join(top, "k%d_%s" % (k, way))
                os.makedirs(d)
                open(os.path.join(d, "restack_base.k"), "w").write(base)
                li = "      " if way == "assemble" else "  "
                ex = extra.replace("@", li + "  ")
                open(os.path.join(d, "r.yaml"), "w").write(yaml(way, mode, keys, shell, ex))
                rc, out = run(binary, d, "restack" if way == "alone" else "assemble", "r.yaml")
                made = os.path.exists(os.path.join(d, "rs.k"))
                ok = rc == want_rc and all(w in out for w in words) and (made if want_rc == 0 else not made)
                if ok and name.startswith("K-5"):
                    ok = all(c[2] not in ("", "0") for c in contacts(os.path.join(d, "rs.k")))
                check("%s [%s]" % (name, "단독" if way == "alone" else "assemble"), ok, (rc, made, out[-300:]))
    finally:
        shutil.rmtree(top, ignore_errors=True)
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
