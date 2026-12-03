#!/usr/bin/env python3
# assemble 의 contact detect `subtract_existing: true` 가 단독 contact 와 같은 세그먼트를 빼는지 같은 덱으로 견주는 회귀 시험
"""assemble contact 의 subtract_existing (2026-12-03 · B10).

왜 이 시험이 있나.

  assemble 의 contact detect 는 `subtract_existing: true` 를 읽기만 하고 버렸다(ModelAssembler 의 TODO — 「For now, skip subtraction
  in assemble mode」). 그래서 단독 `contact` 가 묶인(TIED) 세그먼트를 빼고 만드는 접촉을 assemble 은 면 전체로 만들었다(rc 0 ·
  말 없음). 이제 assemble 도 단독 op 의 함수(`ct_getExistingTiedSegments` · `ct_subtractFaces`)로 같은 뜻을 쓴다.

무엇을 보나(두 덩어리 — PID 1 아래 2×2×1 · PID 2 위 2×2×1, 사이 틈 0.01. detect 는 맞닿은 면 넷에 더해 틈 너머로 이웃한 옆면까지
  쪽마다 N 개를 잡는다 — 대조 E 의 수가 N 이다).
  기존 접촉 꼴마다 단독 contact 와 assemble 을 같은 덱 · 같은 detect 항목(scope: all · auto_create · subtract_existing: true)으로 돌려
  · 둘 다 rc 0 · ★새로 만든 SET_SEGMENT 의 세그먼트(쪽마다 정렬한 네 절점 집합)와 새 접촉 수가 같다 · 기대한 수다
  A TIED 접촉이 SET_SEGMENT 로 맞닿은 면 두 개씩 묶었다 → 쪽마다 N − 2 가 남아 접촉 하나(★예전 assemble 은 N 씩)
  B TIED 접촉이 PID 로(SSTYP 3) 두 파트를 묶었다 → 다 묶였다 · 접촉을 만들지 않는다(★예전 assemble 은 N 씩 만들었다)
  C TIED 접촉이 SET_PART 로 묶었다 → B 와 같다
  D 기존 접촉이 TIED 가 아니다(AUTOMATIC) → 빼지 않는다 · N 씩
  E subtract_existing 없음(대조) → A 덱에서도 N 씩
  F TIED SET_SEGMENT 가 PID 1 쪽은 바깥면 전부 · PID 2 쪽은 두 면만 묶었다 → 빼면 PID 1 쪽이 빈다 · 그 쌍은 건너뛴다(세트 · 접촉 없음 —
    2026-12-03 사용자 결정 「그 쌍은 건너뛴다」 · ★예전엔 둘 다 빌 때만 건너뛰어 세그먼트 0 개인 SET_SEGMENT 와 그 접촉을 rc 0 으로 썼다)
  · assemble 화면이 단독 op 과 같은 말을 한다(A — 「subtracted 2/2 tied segments」 · B · C · F — 「다 묶여 있어 건너뛴다 — 묶이지 않고 남은
    세그먼트 a/b」 — 예전 말은 「all segments tied, skipped」)

usage: test_assemble_contact_subtract.py <KooRemapper 바이너리>
"""
import os
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
    print("  %-100s %s" % (name, "OK" if cond else "FAIL"))
    return cond


def base_deck():
    """PID 1 — z 0~1, PID 2 — z 1.01~2.01 · x · y 0~2 를 2×2 로. 절점 번호: 층 k(0..3) · 격자 (i, j) → 100k + 3j + i + 1."""
    zs = [0.0, 1.0, 1.01, 2.01]
    L = ["*KEYWORD", "*NODE"]
    nid = lambda k, i, j: 100 * k + 3 * j + i + 1
    for k, z in enumerate(zs):
        for j in range(3):
            for i in range(3):
                L.append("%8d%16.6f%16.6f%16.6f" % (nid(k, i, j), float(i), float(j), z))
    L.append("*ELEMENT_SOLID")
    eid = 0
    for pid, (k0, k1) in ((1, (0, 1)), (2, (2, 3))):
        for j in range(2):
            for i in range(2):
                eid += 1
                n = [nid(k0, i, j), nid(k0, i + 1, j), nid(k0, i + 1, j + 1), nid(k0, i, j + 1),
                     nid(k1, i, j), nid(k1, i + 1, j), nid(k1, i + 1, j + 1), nid(k1, i, j + 1)]
                L.append("%8d%8d" % (eid, pid) + "".join("%8d" % x for x in n))
    L += ["*PART", "Lower", "%10d%10d%10d" % (1, 1, 1), "*PART", "Upper", "%10d%10d%10d" % (2, 1, 1),
          "*SECTION_SOLID", "%10d%10d" % (1, 1), "*MAT_ELASTIC", "%10d%10s%10s%10s" % (1, "7.85E-09", "2.10E+05", "0.3")]
    return L, nid


def contact_card(kw, cid, ssid, msid, sstyp, mstyp):
    return ["*CONTACT_%s_ID" % kw, "%10d" % cid, "%10d%10d%10d%10d" % (ssid, msid, sstyp, mstyp),
            "%10s%10s" % ("0.0", "0.0"), "%10s%10s" % ("1.0", "1.0")]


def seg_set(sid, segs):
    return ["*SET_SEGMENT", "%10d" % sid] + ["%10d%10d%10d%10d" % tuple(s) for s in segs]


def variant(name):
    L, nid = base_deck()
    top_of_1 = [(nid(1, i, j), nid(1, i + 1, j), nid(1, i + 1, j + 1), nid(1, i, j + 1)) for j in range(2) for i in range(2)]
    bot_of_2 = [(nid(2, i, j), nid(2, i, j + 1), nid(2, i + 1, j + 1), nid(2, i + 1, j)) for j in range(2) for i in range(2)]
    if name in ("A", "E"):   # TIED 가 SET_SEGMENT 로 두 면씩(i = 0 줄)
        L += seg_set(1, top_of_1[0::2]) + seg_set(2, bot_of_2[0::2]) + contact_card("TIED_SURFACE_TO_SURFACE", 1, 1, 2, 0, 0)
    elif name == "B":
        L += contact_card("TIED_SURFACE_TO_SURFACE", 1, 1, 2, 3, 3)
    elif name == "C":
        L += ["*SET_PART_LIST", "%10d" % 7, "%10d" % 1, "*SET_PART_LIST", "%10d" % 8, "%10d" % 2]
        L += contact_card("TIED_SURFACE_TO_SURFACE", 1, 7, 8, 2, 2)
    elif name == "D":
        L += contact_card("AUTOMATIC_SURFACE_TO_SURFACE", 1, 1, 2, 3, 3)
    elif name == "F":   # TIED SET_SEGMENT — PID 1 쪽은 바깥면 전부 · PID 2 쪽은 두 면만 → 빼면 PID 1 쪽이 빈다
        L += seg_set(1, outer_faces(L, 1)) + seg_set(2, bot_of_2[0::2]) + contact_card("TIED_SURFACE_TO_SURFACE", 1, 1, 2, 0, 0)
    return "\n".join(L + ["*END"]) + "\n"


def outer_faces(L, pid):
    """덱 줄 L 의 *ELEMENT_SOLID 에서 그 PID 육면체들의 바깥면(한 번만 나오는 면) — 네 절점."""
    hexf = ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
    seen, i = {}, L.index("*ELEMENT_SOLID") + 1
    while i < len(L) and not L[i].startswith("*"):
        f = [int(L[i][8 * k:8 * k + 8]) for k in range(10)]
        if f[1] == pid:
            for t in hexf:
                face = tuple(f[2 + k] for k in t)
                seen.setdefault(tuple(sorted(face)), []).append(face)
        i += 1
    return [v[0] for v in seen.values() if len(v) == 1]


def sets(path):
    """{SID: frozenset(정렬한 네 절점)} — *SET_SEGMENT(_TITLE)."""
    out, cur, title, kw = {}, None, False, None
    for l in open(path, encoding="utf-8", errors="replace"):
        l = l.rstrip("\n")
        if l.startswith("*"):
            kw = l.split()[0].upper()
            cur, title = (None, kw.endswith("_TITLE")) if kw.startswith("*SET_SEGMENT") else (False, False)
            continue
        if cur is False or kw is None or not kw.startswith("*SET_SEGMENT") or l.startswith("$") or not l.strip():
            continue
        if title:
            title = False
            continue
        f = [l[10 * k:10 * k + 10].strip() for k in range(4)]
        if cur is None:
            cur = int(f[0])
            out[cur] = set()
            continue
        out[cur].add(tuple(sorted(int(x) for x in f)))
    return {k: frozenset(v) for k, v in out.items()}


def ncontacts(path):
    return sum(1 for l in open(path, encoding="utf-8", errors="replace") if l.startswith("*CONTACT_"))


DETECT = ("  - action: detect\n    scope: all\n    tolerance: 0.1\n    auto_create: true\n    contact_type: auto\n%s")


def run(binary, d, *args):
    p = subprocess.run([binary, *args], cwd=d, capture_output=True, text=True, timeout=600, encoding="utf-8", errors="replace")
    return p.returncode, p.stdout + p.stderr


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="asm_ct_sub_")
    # 덱 → (기대 새 세트의 세그먼트 수 [쪽마다] — N 은 대조 E 의 수, 기대 새 접촉 수, 화면에 나와야 할 말). E 를 먼저 돌려 N 을 잰다
    SKIP = "다 묶여 있어 건너뛴다"
    cases = [("E", False, ["N", "N"], 1, None),
             ("A", True, ["N-2", "N-2"], 1, "subtracted 2/2 tied segments"),
             ("B", True, [], 0, SKIP + " — 묶이지 않고 남은 세그먼트 0/0"),
             ("C", True, [], 0, SKIP + " — 묶이지 않고 남은 세그먼트 0/0"),
             ("D", True, ["N", "N"], 1, None),
             ("F", True, [], 0, SKIP + " — 묶이지 않고 남은 세그먼트 0/")]
    N = None
    try:
        for name, sub, want_sym, want_new, phrase in cases:
            d = os.path.join(root, name)
            os.makedirs(d)
            with open(os.path.join(d, "m.k"), "w") as f:
                f.write(variant(name))
            before_sets = set(sets(os.path.join(d, "m.k")))
            before_ct = ncontacts(os.path.join(d, "m.k"))
            body = DETECT % ("    subtract_existing: true\n" if sub else "")
            with open(os.path.join(d, "c.yaml"), "w") as f:
                f.write("model: m.k\noutput: c_out.k\ncontacts:\n" + body)
            with open(os.path.join(d, "a.yaml"), "w") as f:
                f.write("base_model: m.k\noutput: a_out\noperations:\n  - type: contact\n    contacts:\n" +
                        "".join("    " + l + "\n" for l in body.splitlines()))
            rc_c, out_c = run(binary, d, "contact", "c.yaml")
            rc_a, out_a = run(binary, d, "assemble", "a.yaml")
            tag = "%s(%s)" % (name, {"A": "TIED SET_SEGMENT 두 면씩", "B": "TIED PID", "C": "TIED SET_PART", "D": "AUTOMATIC",
                                    "E": "subtract 없음 대조", "F": "★한쪽만 다 묶임"}[name])
            if not check("%s · 단독 contact · assemble 둘 다 rc 0" % tag, rc_c == 0 and rc_a == 0, (rc_c, out_c[-300:], rc_a, out_a[-300:])):
                continue
            sc = {k: v for k, v in sets(os.path.join(d, "c_out.k")).items() if k not in before_sets}
            sa = {k: v for k, v in sets(os.path.join(d, "a_out.k")).items() if k not in before_sets}
            nc = ncontacts(os.path.join(d, "c_out.k")) - before_ct
            na = ncontacts(os.path.join(d, "a_out.k")) - before_ct
            if name == "E":
                N = len(next(iter(sc.values()))) if sc else None
                check("E · 대조 — 단독 contact 가 쪽마다 같은 수 N(%s ≥ 4)의 세그먼트를 잡는다" % N,
                      N is not None and N >= 4 and len(sc) == 2 and len(set(map(len, sc.values()))) == 1, [len(v) for v in sc.values()])
            want_sizes = [{"N": N, "N-2": (N or 0) - 2}[s] for s in want_sym]
            check("★%s · assemble 이 단독 contact 와 같은 세그먼트 세트를 만든다(번호 · 제목 말고 내용)" % tag,
                  sorted(map(sorted, sc.values())) == sorted(map(sorted, sa.values())),
                  ("contact", [len(v) for v in sc.values()], "assemble", [len(v) for v in sa.values()]))
            check("%s · 새 세트의 세그먼트 수 %s = %s · 새 접촉 %d(단독 · assemble)" % (tag, want_sym, want_sizes, want_new),
                  sorted(len(v) for v in sc.values()) == sorted(want_sizes) and sorted(len(v) for v in sa.values()) == sorted(want_sizes)
                  and nc == want_new and na == want_new,
                  ([len(v) for v in sc.values()], [len(v) for v in sa.values()], nc, na))
            if phrase:
                check("%s · assemble 화면이 단독 op 과 같은 말 「%s」" % (tag, phrase), phrase in out_a and phrase in out_c,
                      [l for l in out_a.splitlines() if "[contact]" in l][:6])
    finally:
        shutil.rmtree(root, ignore_errors=True)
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
