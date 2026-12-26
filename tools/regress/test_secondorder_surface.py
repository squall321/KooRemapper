#!/usr/bin/env python3
# 코너 차례를 모르는 2차 솔리드(ELFORM 25 ~ 28)의 겉면을 세는 op 들이 없는 면을 내지 않고 까닭을 말하는지 보는 회귀 시험
"""**2차 솔리드의 겉면** (2026-12-26 · faces-5).

왜 이 시험이 있나.

  `extract-surface` · `boundary` · `load` · `rbe` · `contact` 가 21 · 40 절점 쐐기와 15 · 20 절점 사면체(ELFORM 25 ~ 28)의 앞 여덟 절점을 육면체의 꼭짓점으로 보고 겉면을
  세었다 — 20 절점 사면체 열둘로 나눈 2 x 1 x 1 상자의 겉면은 삼각형 스물인데 72 장을 냈다(rc 0 · 말 없음).
  매뉴얼은 이 정식들의 절점 차례를 「그림을 보라」 로만 적고(Vol_I `*ELEMENT_SOLID` Remark 2 · p.19-122) 그 그림이 없다. section · surfview · stackdiagram · replace 의 상세
  메시처럼 짐작하지 않고 멈춘다.

시험.

  T-1 ★그 파트의 면을 세야 하는 op 은 rc 1 이고 산출이 없다 — 파트 번호와 정식을 말한다(단독 · assemble). offset 은 ELFORM 27 만 말없이 지었다(20 절점이라 육면체로 보았다)
  T-2 ★파트를 모두 훑는 contact detect 는 그 파트만 빼고 말한다 — 나머지 파트의 접촉은 그대로 만든다. ★`include` 로 이름을 짚은 파트를 못 세면 rc 1 이다(빼고 가면
      접촉이 없는 덱이 rc 0 으로 나갔다). 짚은 파트가 아니라 견줄 상대 가운데 있으면 훑을 때처럼 빼고 말한다
  T-3 거짓 거절이 없다 — 같은 덱의 다른 파트(육면체)에 거는 op 은 예전처럼 된다 · 그 파트의 면을 세지 않는 접촉(파트 번호로 거는 것)도 된다
  T-5 ★`modelmeta` 의 detect 도 그 파트를 빼고 말한다 — 없는 면으로 잰 쌍을 `geometric_edges` 에 냈다. 코너를 아는 2차 솔리드의 쌍은 그대로 있다
  T-4 코너를 아는 2차 솔리드(10 절점 사면체 · 20 절점 육면체)의 윗면은 손으로 센 장수다

usage: test_secondorder_surface.py <KooRemapper 바이너리>
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import elem_decks as E  # noqa: E402

BIN, TMP = "", ""
T10 = ((0, 1), (1, 2), (2, 0), (1, 3), (2, 3), (0, 3))   # N5 ~ N10 (Vol_I Fig 19-31)
FAILS = []


def check(name, ok, detail=""):
    print("  %-112s %s" % (name, "OK" if ok else "FAIL"))
    if not ok:
        FAILS.append("%s   %s" % (name, str(detail)[:500]))


def solid(g, x, z, ef):
    """1 x 1 x 1 칸 하나를 ELFORM ef 의 요소로 — 절점 목록들. 25 · 26 · 28 의 중간절점은 자리만 채운다(코너 차례를 모르는 정식이라 자리를 보지 않는다)"""
    h = g.hexa(x, 0, z)
    if ef == 1:
        return [h]
    if ef == 23:
        return [h + g.mids(h)]
    P = dict(g.pts)
    at = lambda *w: g.node(tuple(sum(k * P[n][j] for k, n in w) for j in range(3)))
    if ef in (16, 26, 27):
        out = []
        for t in ([h[k] for k in s] for s in E.SIX):
            edge = [at((2 / 3, t[a]), (1 / 3, t[b])) if k == 0 else at((1 / 3, t[a]), (2 / 3, t[b])) for a, b in E.TETM for k in (0, 1)]
            face = [at(*[(1 / 3, t[k]) for k in f]) for f in ((0, 1, 2), (0, 1, 3), (1, 2, 3), (0, 2, 3))]
            out.append(t + (edge + face if ef == 27 else g.mids(t, T10) + ([] if ef == 16 else face + [at(*[(0.25, n) for n in t])])))
        return out
    out = []
    for w in ((0, 1, 2, 4, 5, 6), (0, 2, 3, 4, 6, 7)):
        c = [h[k] for k in w]
        n = {25: 21, 28: 40}[ef]
        out.append(c + [at((1 - (k + 1) / (n + 1), c[k % 6]), ((k + 1) / (n + 1), c[(k + 1) % 6])) for k in range(n - 6)])
    return out


def deck(ef):
    """파트 1 — z 0 ~ 1 의 2 x 1 x 1 상자(ELFORM ef) · 파트 2 — 그 위 z 1 ~ 2 의 육면체 상자(절점을 나누지 않는다) · 파트 3 — 그 위 z 2 ~ 3 의 육면체 상자"""
    g, els = E.Grid(), []
    for x in (0, 1):
        els += [(1, n) for n in solid(g, x, 0, ef)]
    pts = list(g.pts)
    for p in (2, 3):
        q = E.Grid()
        for x in (0, 1):
            els.append((p, [n + len(pts) for n in q.hexa(x, 0, p - 1)]))
        pts += [(n + len(pts), xyz) for n, xyz in q.pts]
    cards = []
    for i, (p, n) in enumerate(els, 1):
        cards += ["*ELEMENT_SOLID"] + E.rows(i, p, n, two=len(n) > 8)
    for p in (1, 2, 3):
        cards += ["*PART", "box%d" % p, ("c", p, p, 1), "*SECTION_SOLID", ("c", p, ef if p == 1 else 1)]
    return E.deck(cards + E.STEEL, pts)


def run(text, cfg, *args):
    d = tempfile.mkdtemp(dir=TMP)
    with open(os.path.join(d, "in.k"), "w", newline="\n") as f:
        f.write(text)
    if cfg is not None:
        with open(os.path.join(d, "c.yaml"), "w", newline="\n") as f:
            f.write(cfg)
    r = subprocess.run([BIN, *args], cwd=d, capture_output=True, text=True, errors="replace", timeout=300)
    o = os.path.join(d, "o.k_modelmeta.json" if args[0] == "modelmeta" else "o.k")
    return r.returncode, r.stdout + r.stderr, open(o, errors="replace").read() if os.path.exists(o) else ""


ONE = "model: in.k\noutput: o.k\n"
MANY = "base_model: in.k\noutput: o.k\noperations:\n"


def item(**kv):
    """목록 항목 하나 — 키마다 한 줄"""
    L = ["%s: %s\n" % (k, v) for k, v in kv.items()]
    return "- " + "  ".join(L)


def bc(p, z):
    return item(part=p, dof="all", direction="[0, 0, %d]" % z, select="direction", angle=45)


def load(p, z):
    return item(part=p, mode="pressure", value=1.0, direction="[0, 0, %d]" % z, select="direction", angle=45) + "  curve:\n    - [0.0, 0.0]\n    - [1.0, 1.0]\n"


def rbe(p, z):
    return item(part=p, select="direction", direction="[0, 0, %d]" % z, type="rbe2", mode="spider")


def detect(**kv):
    return item(action="detect", type="tied", auto_create="true", tolerance=0.1, **kv)


SIDE = "{pid: %d, as_segment: true%s}"


def make(a, b, facing=""):
    return item(action="create", type="tied", slave=SIDE % (a, facing), master=SIDE % (b, facing))


def ind(text, n):
    return "".join(" " * n + l for l in text.splitlines(True))


def cases(p, z):
    """파트 p 의 z 쪽 면을 세는 설정들 — {이름: (설정 글, 명령)}"""
    out = {}
    for name, key, item in (("boundary", "boundaries", bc(p, z)), ("load", "loads", load(p, z)), ("rbe", "rbe", rbe(p, z)),
                            ("contact create", "contacts", make(p, 2)), ("contact create facing", "contacts", make(p, 2, ", facing: true")),
                            ("contact detect", "contacts", detect(slave="{pid: %d}" % p, master="{pid: 2}"))):
        op = name.split()[0]
        out[name + " (단독)"] = (ONE + key + ":\n" + ind(item, 2), op)
        out[name + " (assemble)"] = (MANY + "  - type: %s\n    %s:\n" % (op, key) + ind(item, 6), "assemble")
    out["offset (assemble)"] = (MANY + "  - type: offset\n    source_pid: %d\n    offset_direction: %s\n    thickness: 0.5\n    num_layers: 1\n    connection_mode: tied\n    output_pid: 9\n"
                                "    material_card: |\n      *MAT_ELASTIC\n           @MID@  7.85e-9    1000.0       0.3\n" % (p, "+z" if z > 0 else "-z"), "assemble")
    out["extract_surface (assemble)"] = (MANY + "  - type: extract_surface\n    target_pid: %d\n    face: top\n    output_pid: 9\n    thickness: 0.1\n" % p, "assemble")
    return out


def top(text, pid):
    r = run(text, None, "extract-surface", "in.k", "o.k", "--face", "top", "--pid", str(pid), "--output-pid", "9", "--thickness", "0.1")
    m = re.search(r"윗면 (\d+)", r[1])
    return r + (int(m.group(1)) if m else -1,)


def main(binary):
    global BIN, TMP
    BIN, TMP = os.path.abspath(binary), tempfile.mkdtemp(prefix="so_surface_")
    try:
        for ef in (25, 26, 27, 28):
            text = deck(ef)
            says = lambda log: "PID 1(ELFORM %d" % ef in log
            rc, log, out, n = top(text, 1)
            check("T-1 ★ELFORM %d · extract-surface — rc 1 · 산출 없음 · 까닭" % ef, rc == 1 and not out and says(log), (rc, n, log[-300:]))
            for name, (cfg, op) in cases(1, 1).items():
                rc, log, out = run(text, cfg, op, "c.yaml")
                if name.startswith("offset"):                # 이 op 은 20 절점 육면체 원천만 받는다고 말한다
                    check("T-1 ★ELFORM %d · %s — rc 1 · 산출 없음 · 까닭" % (ef, name), rc == 1 and not out and "20 절점 육면체가 아니다" in log, (rc, log[-400:]))
                    continue
                check("T-1 ★ELFORM %d · %s — rc 1 · 산출 없음 · 까닭" % (ef, name), rc == 1 and not out and says(log), (rc, log[-400:]))
        text = deck(27)
        for name, cfg, op in (("단독", ONE + "contacts:\n" + ind(detect(scope="all"), 2), "contact"),
                              ("assemble", MANY + "  - type: contact\n    contacts:\n" + ind(detect(scope="all"), 6), "assemble")):
            rc, log, out = run(text, cfg, op, "c.yaml")
            check("T-2 ★contact detect 모든 파트(%s) — 파트 2 · 3 의 접촉 하나 · 뺀 파트를 말한다" % name,
                  rc == 0 and len(re.findall(r"^\*CONTACT_", out, re.M)) == 1 and "[WARN]" in log and "PID 1(ELFORM 27" in log, (rc, len(re.findall(r"^\*CONTACT_", out, re.M)), log[-500:]))
        for name, op, head, n in (("단독", "contact", ONE + "contacts:\n", 2), ("assemble", "assemble", MANY + "  - type: contact\n    contacts:\n", 6)):
            rc, log, out = run(text, head + ind(detect(scope="target_vs_all", include='["box1"]'), n), op, "c.yaml")
            check("T-2 ★contact detect 이름으로 짚은 파트(%s) — rc 1 · 산출 없음 · 까닭" % name, rc == 1 and not out and "PID 1(ELFORM 27" in log, (rc, log[-500:]))
            rc, log, out = run(text, head + ind(detect(scope="target_vs_all", include='["box2"]'), n), op, "c.yaml")
            check("T-2 contact detect 이름으로 짚은 육면체 파트(%s) — 파트 3 과의 접촉 하나 · 견줄 상대에서 뺀 파트를 말한다" % name,
                  rc == 0 and len(re.findall(r"^\*CONTACT_", out, re.M)) == 1 and "[WARN]" in log and "PID 1(ELFORM 27" in log, (rc, log[-500:]))
        for ef, want in ((25, [(2, 3)]), (26, [(2, 3)]), (27, [(2, 3)]), (28, [(2, 3)]), (16, [(1, 2), (2, 3)]), (23, [(1, 2), (2, 3)])):
            rc, log, out = run(deck(ef), ONE + "detect: true\n", "modelmeta", "c.yaml")
            got = sorted((e["a"], e["b"]) for e in json.loads(out)["connectivity"]["geometric_edges"]) if rc == 0 else None
            check("T-5 ★modelmeta detect · ELFORM %d — 쌍 %s%s" % (ef, want, "" if ef in (16, 23) else " · 뺀 파트를 말한다"),
                  got == want and any("geometric_edges" in l and "[WARN]" in l and "PID 1(ELFORM %d" % ef in l for l in log.splitlines()) == (ef not in (16, 23)), (rc, got, log[-400:]))
        rc, log, out, n = top(text, 2)
        check("T-3 같은 덱의 육면체 파트 · extract-surface — 윗면 2 장", rc == 0 and n == 2, (rc, n, log[-300:]))
        for name, (cfg, op) in cases(3, 1).items():
            rc, log, out = run(text, cfg, op, "c.yaml")
            check("T-3 같은 덱의 육면체 파트 · %s — 된다" % name, rc == 0 and out and "ELFORM 27" not in log, (rc, log[-400:]))
        rc, log, out = run(text, ONE + "contacts:\n" + ind(item(action="create", type="automatic_surface_to_surface", slave="{pid: 1}", master="{pid: 2}"), 2), "contact", "c.yaml")
        check("T-3 파트 번호로 거는 접촉 — 면을 세지 않으니 된다", rc == 0 and "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE" in out, (rc, log[-400:]))
        for ef, want in ((16, 4), (23, 2)):
            rc, log, out, n = top(deck(ef), 1)
            check("T-4 ELFORM %d · extract-surface — 윗면 %d 장" % (ef, want), rc == 0 and n == want, (rc, n, log[-300:]))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n실패 %d" % len(FAILS))
    for f in FAILS:
        print("  FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
