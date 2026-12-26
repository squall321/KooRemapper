#!/usr/bin/env python3
# cnrb2spring · 단독 merge · hfdamp · cclip 이 COMPOSITE · 옵션 변형 블록을 공용 카드 걸음으로 읽는지 보는 회귀 시험(2026-12-04)
"""COMPOSITE 를 아는 걸음 전부 — cnrb2spring · 단독 merge · hfdamp · cclip(2026-12-04 · 사용자 결정 「COMPOSITE 를 아는 걸음 전부」).

왜 이 시험이 있나.

  네 op 은 덱의 요소 카드를 저마다 토큰 · 줄을 세어 걸었다. 공용 리더(D17)가 COMPOSITE 층 카드 · `_ORTHO` 방향 줄 · 2차 절점 줄을 알게
  된 뒤에도 그 걸음은 몰라 — cnrb2spring 은 그런 블록이 있으면 덱 전체를 거절했고(「다룰 수 없는 요소 카드 배치」), 단독 merge 는 솔리드
  코너만 「쓰이는 절점」 으로 세어 셸 · 두께 셸 · COMPOSITE · 2차 중간절점을 고아로 지웠고(없는 절점을 가리키는 덱 · rc 0), hfdamp
  selective 는 두 줄 꼴 솔리드(ORTHO · DOF · 2차)를 절점 줄 하나로 읽어 그 파트의 시간 간격을 재지 않았고 COMPOSITE 셸을 파트 MID 로
  쟀고, cclip 은 대상 솔리드를 지우며 ORTHO 방향 줄 · 20 절점 카드의 둘째 절점 줄을 블록에 남겼다(rc 0). 이제 넷 다 정본 걸음
  (`forEachElementCard` — 공용 리더의 카드 자리)을 쓴다.

무엇을 보나.
  C-1 ★cnrb2spring — COMPOSITE 셸(층 카드 둘) · `_ORTHO` 솔리드가 든 덱을 변환한다(rc 0) · 체결부 카드(*ELEMENT_BEAM · *SECTION_BEAM ·
      *DEFINE_COORDINATE_SYSTEM · 스프링 재질)가 맨 덱의 산출과 같다 · COMPOSITE 를 다른 옵션과 쌓은 꼴(`_COMPOSITE_OFFSET`)은 예전처럼 거절
  C-2 ★단독 merge — 합치지 않는 요소(셸 · COMPOSITE 셸 · 두께 셸 · ELFORM 23 2차 솔리드 · 보)가 쓰는 절점이 산출 *NODE 에 다 있다
  C-3 ★hfdamp selective — 두 줄 꼴 솔리드 파트(`_ORTHO` · `_DOF` · `_H20` · `_H8TOH20`)도 시간 간격을 잰다 · COMPOSITE 셸은 층 MID 로
      잰다(층 재질의 E 를 4 배로 하면 그 파트의 min_dt 가 0.5 배 — 파트 MID 는 그대로)
  C-4 ★cclip — `_ORTHO` · `_H20` 대상 솔리드를 지우면 그 블록에 줄이 남지 않는다 · COMPOSITE 셸 대상은 rc 1 「솔리드 파트가 아니다」

  C-5 ★N4 를 0 이나 빈칸으로 적은 삼각형 COMPOSITE 셸을 앞 요소의 층 카드로 삼키지 않는다(2026-12-26 — 셋 가운데 하나만 셌다)

usage: test_composite_walkers.py <KooRemapper 바이너리>
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import tempfile

FAILS, OKS = [], []
HERE = os.path.dirname(os.path.abspath(__file__))
KR = os.path.dirname(os.path.dirname(HERE))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


TV = load("test_variant_elements")
TC = load("test_cnrb2spring")


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-500:]))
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


def blocks(text):
    """키워드 → 데이터 줄들(주석 · 빈 줄 뺌, 같은 키워드는 이어 붙인다)."""
    out, kw = {}, None
    for l in text.split("\n"):
        if l.startswith("*"):
            kw = l.split()[0].upper()
            out.setdefault(kw, [])
            continue
        if kw and l.strip() and not l.startswith("$"):
            out[kw].append(l.rstrip())
    return out


def stage_variants(binary, root, tag):
    d = os.path.join(root, tag)
    os.makedirs(d)
    write(os.path.join(d, "box.yaml"), TV.BOX)
    run(binary, d, "generate", "box", "box.yaml")
    txt, cards = TV.with_variants(read(os.path.join(d, "box.k")))
    write(os.path.join(d, "m.k"), txt)
    return d, txt, cards


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    binary = os.path.abspath(sys.argv[1])
    root = tempfile.mkdtemp(prefix="compw_")
    try:
        print("[C-1 cnrb2spring]")
        d = os.path.join(root, "c1")
        os.makedirs(d)
        plain = TC.shell_deck()
        write(os.path.join(d, "p.k"), plain)
        # PID 700 셸을 COMPOSITE 로(요소마다 층 카드 둘 — 넷째 칸은 빈칸) · 떨어진 `_ORTHO` 솔리드 하나(PID 800)
        L = plain.split("\n")
        i = L.index("*ELEMENT_SHELL")
        j = i + 1
        while not L[j].startswith("*"):
            j += 1
        top = [l for l in L[i + 1:j] if int(l[8:16]) == 700]
        bot = [l for l in L[i + 1:j] if int(l[8:16]) != 700]
        comp = ["*ELEMENT_SHELL_COMPOSITE"]
        for l in top:
            comp += [l, "%10d%10.4f%10.2f%10s%10d%10.4f%10.2f" % (700, 0.5, 0.0, "", 700, 0.5, 90.0)]
        nd = L.index("*NODE") + 1
        extra_nodes = [TC.node(901 + k, 100.0 + (k & 1), float((k >> 1) & 1), float(k >> 2)) for k in range(8)]
        ortho = ["*ELEMENT_SOLID_ORTHO", "%8d%8d" % (801, 800), "".join("%8d" % (901 + k) for k in (0, 1, 3, 2, 4, 5, 7, 6)),
                 "%16.6f%16.6f%16.6f" % (1.0, 0.0, 0.0), "%16.6f%16.6f%16.6f" % (0.0, 1.0, 0.0),
                 "*PART", "ORTHO 800", "%10d%10d%10d" % (800, 800, 500), "*SECTION_SOLID", "%10d%10d" % (800, 1)]
        L2 = L[:nd] + extra_nodes + L[nd:i] + ["*ELEMENT_SHELL"] + bot + comp + ortho + L[j:]
        write(os.path.join(d, "c.k"), "\n".join(L2))
        for tag in ("p", "c"):
            write(os.path.join(d, tag + ".yaml"), "model: %s.k\noutput: %s_out.k\naxis: z\n" % (tag, tag))
        rcp, outp = run(binary, d, "cnrb2spring", "p.yaml")
        rc, out = run(binary, d, "cnrb2spring", "c.yaml")
        ok = rcp == 0 and rc == 0 and os.path.exists(os.path.join(d, "c_out.k"))
        check("★C-1 cnrb2spring — COMPOSITE 셸(층 카드) · _ORTHO 솔리드가 든 덱을 변환한다(rc 0 · 예전엔 「다룰 수 없는 요소 카드 배치」)",
              ok, (rcp, rc, out[-300:]))
        if ok:
            bp, bc = blocks(read(os.path.join(d, "p_out.k"))), blocks(read(os.path.join(d, "c_out.k")))
            same = all(bp.get(k) == bc.get(k) and bp.get(k) for k in ("*ELEMENT_BEAM", "*SECTION_BEAM", "*DEFINE_COORDINATE_SYSTEM", "*MAT_NONLINEAR_ELASTIC_DISCRETE_BEAM"))
            check("C-1 체결부 카드(*ELEMENT_BEAM · *SECTION_BEAM · *DEFINE_COORDINATE_SYSTEM · 스프링 재질)가 맨 덱의 산출과 같다 · COMPOSITE 층 줄 그대로",
                  same and "\n".join(comp[1:]) in read(os.path.join(d, "c_out.k")),
                  [(k, bp.get(k), bc.get(k)) for k in ("*ELEMENT_BEAM",)])
        write(os.path.join(d, "o.k"), read(os.path.join(d, "c.k")).replace("*ELEMENT_SHELL_COMPOSITE", "*ELEMENT_SHELL_COMPOSITE_OFFSET"))
        write(os.path.join(d, "o.yaml"), "model: o.k\noutput: o_out.k\naxis: z\n")
        rc, out = run(binary, d, "cnrb2spring", "o.yaml")
        check("C-1 COMPOSITE 를 다른 옵션과 쌓은 꼴(_COMPOSITE_OFFSET — 줄 수를 모른다)은 예전처럼 거절 · 산출 없음",
              rc != 0 and "다룰 수 없는 요소 카드" in out and not os.path.exists(os.path.join(d, "o_out.k")), (rc, out[-300:]))

        print("[C-2 단독 merge]")
        d = os.path.join(root, "c2")
        os.makedirs(d)
        co = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1), (0, 0, 2), (1, 0, 2), (1, 1, 2), (0, 1, 2)]
        Lm = ["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (k + 1, *p) for k, p in enumerate(co)]
        vL, _cards = TV.variant_blocks(x0=10.0)
        vnodes = vL[1:vL.index(next(l for l in vL if l.startswith("*ELEMENT")))]
        # 보 하나 · 맨 셸 하나(떨어진 절점) · ELFORM 23 2차 솔리드 하나(떨어진 절점 — 중간절점 열둘)
        bx = [(50, 0, 0), (51, 0, 0), (51, 1, 0), (50, 1, 0), (50, 0, 1), (51, 0, 1), (51, 1, 1), (50, 1, 1)]
        q = list(range(201, 209))
        qn = ["%8d%16.6f%16.6f%16.6f" % (q[k], *bx[k]) for k in range(8)]
        mids = []
        for k, (a, b) in enumerate(((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))):
            mids.append(221 + k)
            qn.append("%8d%16.6f%16.6f%16.6f" % ((221 + k,) + tuple((bx[a][c] + bx[b][c]) / 2 for c in range(3))))
        other = ["%8d%16.6f%16.6f%16.6f" % (301 + k, *p) for k, p in enumerate([(60, 0, 0), (61, 0, 0), (61, 1, 0), (60, 1, 0), (70, 0, 0), (71, 0, 0)])]
        Lm += vnodes + qn + other
        Lm += ["*ELEMENT_SOLID", "%8d%8d" % (1, 1) + "".join("%8d" % v for v in range(1, 9)),
               "%8d%8d" % (2, 2) + "".join("%8d" % v for v in range(5, 13)),
               "%8d%8d" % (21, 21), "".join("%8d" % v for v in (q + mids)[:10]), "".join("%8d" % v for v in (q + mids)[10:]),
               "*ELEMENT_SHELL", "%8d%8d%8d%8d%8d%8d" % (31, 31, 301, 302, 303, 304),
               "*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (41, 41, 305, 306, 0)]
        Lm += vL[len(vnodes) + 1:]   # 변형 블록 · 그 *PART · *SECTION · *MAT(절점은 위 *NODE 에 넣었다)
        Lm += ["*PART", "a", "%10d%10d%10d" % (1, 1, 1), "*PART", "b", "%10d%10d%10d" % (2, 1, 1),
               "*PART", "q", "%10d%10d%10d" % (21, 21, 1), "*PART", "s", "%10d%10d%10d" % (31, 31, 1),
               "*PART", "bm", "%10d%10d%10d" % (41, 41, 1), "*SECTION_SOLID", "%10d%10d" % (1, 1), "*SECTION_SOLID", "%10d%10d" % (21, 23),
               "*SECTION_SHELL", "%10d%10d" % (31, 16), "%10.3f" % 1.0, "*SECTION_BEAM", "%10d%10d" % (41, 1), "%10.3f" % 1.0,
               "*MAT_ELASTIC", "%10d%10.3e%10.1f%10.2f" % (1, 7.85e-9, 210000.0, 0.3), "*END"]
        write(os.path.join(d, "m.k"), "\n".join(Lm) + "\n")
        write(os.path.join(d, "mg.yaml"), "model: m.k\noutput: o.k\ndirection: z\nmethod: vrh\nmerge:\n  - pids: [1, 2]\n    name: M\n")
        rc, out = run(binary, d, "merge", "mg.yaml")
        o = read(os.path.join(d, "o.k")) if rc == 0 and os.path.exists(os.path.join(d, "o.k")) else ""
        have = set()
        kw = None
        for l in o.split("\n"):
            if l.startswith("*"):
                kw = l.split()[0]
                continue
            if kw == "*NODE" and l.strip() and not l.startswith("$"):
                have.add(int(l[:8]))
        used_v = set()
        for ks, cs in _cards.items():
            for g in cs:
                for l in g:
                    if "." in l:
                        continue
                    nums = [int(l[k:k + 8]) for k in range(0, len(l), 8) if l[k:k + 8].strip()]
                    used_v |= {n for n in nums if 900000 < n < 900200}
        want = used_v | set(q) | set(mids) | {301, 302, 303, 304, 305, 306}
        miss = sorted(want - have)
        check("★C-2 merge — 합치지 않는 요소(COMPOSITE · 두께 셸 · 변형 솔리드 · ELFORM 23 중간절점 · 셸 · 보)의 절점 %d 개가 산출 *NODE 에 다 있다"
              % len(want), rc == 0 and bool(o) and not miss, (rc, len(miss), miss[:10], out[-300:]))

        print("[C-3 hfdamp selective]")
        d, txt, cards = stage_variants(binary, root, "c3")

        def targeted(tag, text):
            write(os.path.join(d, tag + ".k"), text)
            write(os.path.join(d, tag + ".yaml"), "model: %s.k\noutput: %s_out.k\ndt_target: 1.0\ncdamp: 0.99\nfhigh_ratio: 100.0\n"
                                                  "mode: selective\ntssfac: 0.9\n" % (tag, tag))
            rc, out = run(binary, d, "hfdamp", tag + ".yaml")
            got = {int(m.group(1)): float(m.group(2)) for m in re.finditer(r"PID=(\d+)\s+min_dt=([-+.\deE]+)", out)}
            return rc, out, got
        rc, out, got = targeted("h", txt)
        want = {1, 902, 903, 904, 906, 908}
        check("★C-3 hfdamp — 두 줄 꼴 솔리드(_ORTHO · _DOF · _H20 · _H8TOH20)도 잰다: 대상 %s(두께 셸 905 · 907 은 예전처럼 재지 않는다)"
              % sorted(want), rc == 0 and set(got) == want, (rc, sorted(got), out[-300:]))
        stiff = txt.replace("%10d%10.3e%10.1f%10.2f" % (910, 7.85e-9, 210000.0, 0.3), "%10d%10.3e%10.1f%10.2f" % (910, 7.85e-9, 840000.0, 0.3))
        rc2, out2, got2 = targeted("h2", stiff)
        ratio = got2.get(906, 0) / got.get(906, 1) if got.get(906) else 0
        check("★C-3 COMPOSITE 셸은 층 MID(910)로 잰다 — 층 재질 E × 4 → PID 906 min_dt × %.4f(기대 0.5) · 파트 MID 909 는 그대로" % ratio,
              rc2 == 0 and abs(ratio - 0.5) < 1e-3, (got.get(906), got2.get(906), out2[-200:]))

        print("[C-4 cclip]")
        d = os.path.join(root, "c4")
        os.makedirs(d)
        shutil.copy(os.path.join(KR, "examples", "cclip", "gen_board.yaml"), os.path.join(d, "gen_board.yaml"))
        run(binary, d, "generate", "box", "gen_board.yaml")
        txt, cards = TV.with_variants(read(os.path.join(d, "clip_board.k")))
        # ORTHO 블록에 대상이 아닌 파트(903)의 카드 하나를 더 둔다 — 블록이 남아도 지운 카드의 방향 줄이 고아로 남지 않는지 본다
        keep = cards["*ELEMENT_SOLID_ORTHO"][0][:]
        keep = ["%8d%8d" % (900299, 903)] + keep[1:]
        last = "\n".join(cards["*ELEMENT_SOLID_ORTHO"][-1])
        txt = txt.replace(last, last + "\n" + "\n".join(keep), 1)
        write(os.path.join(d, "v.k"), txt)
        base_cfg = read(os.path.join(KR, "examples", "cclip", "cclip.yaml"))
        for pid, kw in ((902, "*ELEMENT_SOLID_ORTHO"), (904, "*ELEMENT_SOLID_H20")):
            cfg = base_cfg.replace("model: clip_board.k", "model: v.k").replace("output: clip_board_cclip", "output: o%d" % pid) \
                          .replace("- pid: 2", "- pid: %d" % pid)
            write(os.path.join(d, "c%d.yaml" % pid), cfg)
            rc, out = run(binary, d, "cclip", "c%d.yaml" % pid)
            o = read(os.path.join(d, "o%d.k" % pid)) if rc == 0 and os.path.exists(os.path.join(d, "o%d.k" % pid)) else ""
            left = blocks(o).get(kw, []) if o else ["(산출 없음)"]
            want = keep if pid == 902 else []
            check("★C-4 cclip — %s 파트 %d 를 지우면 그 블록에 %s(예전엔 방향 줄 · 둘째 절점 줄이 고아로 남았다)"
                  % (kw, pid, "남는 파트 903 카드 넉 줄만 남는다" if want else "줄이 남지 않는다"),
                  rc == 0 and left == [l.rstrip() for l in want], (rc, left[:6], out[-300:]))
        cfg = base_cfg.replace("model: clip_board.k", "model: v.k").replace("output: clip_board_cclip", "output: o906").replace("- pid: 2", "- pid: 906")
        write(os.path.join(d, "c906.yaml"), cfg)
        rc, out = run(binary, d, "cclip", "c906.yaml")
        check("C-4 cclip — COMPOSITE 셸 대상(906)은 rc 1 · 「솔리드 파트가 아니다」(예전엔 글 없이 rc 1)",
              rc == 1 and "솔리드 파트가 아니다" in out and not os.path.exists(os.path.join(d, "o906.k")), (rc, out[-300:]))

        # ── C-5 N4 가 0 · 빈칸인 삼각형 ─────────────────────────────────
        print("[C-5 COMPOSITE 삼각형]")
        cell = lambda n, *v: "".join("%*s" % (n, x) for x in v)
        for name, card in (("0", lambda *v: cell(8, *v, 0)), ("빈칸", lambda *v: cell(8, *v)), ("콤마로 적은 0", lambda *v: ",".join(map(str, v + (0,)))), ("N3 과 같은 번호", lambda *v: cell(8, *v, v[-1]))):
            rows = [x for i, q in enumerate(((1, 2, 3), (1, 3, 4), (4, 3, 5))) for x in (card(i + 1, 1, *q), cell(10, 1, 0.5, 0.0, "", 1, 0.5, 90.0))]
            pts = ((0, 0), (1, 0), (1, 1), (0, 1), (0.5, 2))
            write(os.path.join(root, "tri.k"), "\n".join(["*KEYWORD", "*NODE"] + ["%8d%16.6f%16.6f%16.6f" % (i + 1, x, y, 0) for i, (x, y) in enumerate(pts)] + [
                "*PART", "p", cell(10, 1, 1, 1), "*SECTION_SHELL", cell(10, 1, 2), cell(10, 1.0, 1.0, 1.0, 1.0), "*MAT_ELASTIC", cell(10, 1, "7.8e-9", "2.1e5", 0.3), "*ELEMENT_SHELL_COMPOSITE"] + rows + ["*END", ""]))
            rc, out = run(binary, root, "info", "tri.k")
            n = re.search(r"^Elements:\s+(\d+)", out, re.M)
            check("%sC-5 N4 가 %s 인 삼각형 셋을 다 센다" % ("" if name[0] == "N" else "★", name), n and n.group(1) == "3", (rc, n and n.group(0)))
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
