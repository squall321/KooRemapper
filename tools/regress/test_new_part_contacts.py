#!/usr/bin/env python3
# apply_carryover_plan 의 new_part_contacts(report · inherit)가 새 파트에 닮은 옛 파트의 접촉을 규칙대로 물려주는지 보는 회귀 시험
"""새 파트가 닮은 옛 파트의 접촉을 물려받기(DF-RL3 (e) · 설계 docs/02-design/features/new-part-contacts-1221.design.md).

왜 이 시험이 있나 (2026-12-22).

  CAD 개정에 새로 생긴 파트는 덱의 어느 접촉에도 들지 않은 채 들어갔고 아무도 그 사실을 말하지 않았다(접촉 없는 파트는 다른 파트를
  뚫고 지나가는데 솔버는 정상 종료한다). 기본 `report` 는 덱을 그대로 두고 말만 하고, `inherit` 는 규칙 일곱으로 물려준다.

신탁(이 시험이 따로 짓는다 — 바이너리의 보고를 믿지 않는다).
  · 덱은 정육면체 파트들이다 — 옛 파트 B=1(x 0~1) · 상대 Q=2(x 1~2 · B 에 닿음) · R=3(x 9~10 · 멂) · 새 파트 N=10
  · 물려받은 접촉의 글자는 원본 블록에서 이 시험이 손으로 바꾼 글자와 줄마다 같아야 한다
  · 접촉 · 세트 밖의 줄은 report 산출과 같아야 한다

무엇을 보나.
  A 기본값(덱 그대로 · 경고 · 목록 · 값 꼴) · B 파트로 걸린 접촉 베끼기(꼴 여섯 × ID · MPP · 쉼표 · i10) · C 전체 접촉(규칙 1) ·
  D 파트 세트(더하기 · 베끼기 · 범위 · 못 고치는 꼴 · 다른 카드) · E 묶음 접촉(닿음 · 떨어짐 · 옮긴 상대) · F 옮길 수 없는 것 ·
  G 새 파트 둘 · 지워지는 상대 · 근거 없음 · H 인클루드 · I 거절되는 계획

usage: test_new_part_contacts.py <KooRemapper 바이너리>
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, OKS = [], []
OP = "apply_carryover_plan"
TMP = ""


def check(name, cond, detail=""):
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[:700]))
    print("  %-90s %s" % (name[:90], "OK" if cond else "FAIL"))
    return cond


def sha(b):
    return hashlib.sha256(b).hexdigest()


# ── 메시 ─────────────────────────────────────────────────────────────────────
def cube(pid, x, nid, eid, y=0.0, z=0.0, n=2, size=1.0):
    """변 size 의 정육면체를 n^3 육면체로 — (절점 {nid: xyz}, 요소 [(eid, pid, 여덟 절점)])"""
    h, nodes, ids = size / n, {}, {}
    for k in range(n + 1):
        for j in range(n + 1):
            for i in range(n + 1):
                ids[i, j, k] = nid
                nodes[nid] = (x + i * h, y + j * h, z + k * h)
                nid += 1
    elems = []
    for k in range(n):
        for j in range(n):
            for i in range(n):
                elems.append((eid, pid, [ids[a] for a in ((i, j, k), (i + 1, j, k), (i + 1, j + 1, k), (i, j + 1, k),
                                                          (i, j, k + 1), (i + 1, j, k + 1), (i + 1, j + 1, k + 1), (i, j + 1, k + 1))]))
                eid += 1
    return nodes, elems


def node_lines(nodes, w=8):
    return ["%*d%16.9e%16.9e%16.9e" % ((w, i) + tuple(p)) for i, p in sorted(nodes.items())]


def elem_lines(elems, w=8):
    return ["".join("%*d" % (w, v) for v in [e, p] + ns) for e, p, ns in elems]


def part_lines(pid, secid=1, mid=1):
    return ["part %d" % pid, "%10d%10d%10d" % (pid, secid, mid)]


def fields(*v):
    return "".join("%10s" % ("" if x is None else x) for x in v)


def card1(a, b, sa, sb, *rest):
    return fields(a, b, sa, sb, *rest)


C2 = fields("0.2", "0.1", "0.0", "0.0", "20.0", 0, "0.0", "1.0E+20")
C3 = fields("1.0", "1.0", "0.05", "0.05", "1.0", "1.0", "1.0", "1.0")


def contact(kind, a, b, sa, sb, cid=None, mpp=False, title="AB, C to D", opt=(), comma=False, c1=None):
    """접촉 블록의 줄들 — cid 가 있으면 _ID, mpp 면 _MPP(MPP 1 카드)"""
    L = ["*CONTACT_" + kind + ("_MPP" if mpp else "") + ("_ID" if cid is not None else "")]
    if cid is not None:
        L += ["$#     cid", "%10d%s" % (cid, title)]
    if mpp:
        L += [fields(0, 200, 3, 2)]
    L += ["$#    ssid      msid     sstyp     mstyp"]
    L += [c1 or (",".join(str(v) for v in (a, b, sa, sb, 0, 0, 1, 1)) if comma else card1(a, b, sa, sb, 0, 0, 1, 1)), C2, C3]
    return L + list(opt)


class Deck:
    """시험 덱 — 파트마다 정육면체 하나. extra 는 *END 앞에 붙는 줄들"""

    def __init__(self, places=((1, 0.0), (2, 1.0), (3, 9.0)), i10=False):
        self.i10, self.nodes, self.elems, self.pids, self.extra = i10, {}, [], [], []
        nid, eid = 1, 1
        self.of = {}
        for pid, x in places:
            ns, es = cube(pid, x, nid, eid)
            self.of[pid] = (sorted(ns), [e[0] for e in es])
            self.nodes.update(ns)
            self.elems += es
            self.pids.append(pid)
            nid += len(ns)
            eid += len(es)
        self.sections = ["*SECTION_SOLID", fields(1, 1), "*MAT_ELASTIC", fields(1, "7.85e-9", "2.1e5", "0.3")]

    def lines(self):
        w = 10 if self.i10 else 8
        L = ["*KEYWORD" + (" I10=Y" if self.i10 else ""), "*NODE"] + node_lines(self.nodes, w) + ["*ELEMENT_SOLID"] + elem_lines(self.elems, w)
        for p in self.pids:
            L += ["*PART"] + part_lines(p)
        return L + self.sections + list(self.extra) + ["*END"]

    def text(self):
        return "\n".join(self.lines()) + "\n"


def fragment(pid, nodes, elems, secid=1, mid=1, shell=False):
    kw = "*ELEMENT_SHELL" if shell else "*ELEMENT_SOLID"
    L = ["*KEYWORD", "*NODE"] + node_lines(nodes) + [kw] + elem_lines(elems) + ["*PART"] + part_lines(pid, secid, mid) + ["*END"]
    return ("\n".join(L) + "\n").encode()


def frag_head(name, data, pid, nodes, elems, secid=1, mid=1):
    ids = [e[0] for e in elems]
    return {"ok": True, "file": name, "pid": pid, "secid": secid, "mid": mid, "new_section": None,
            "ranges": {"node": [min(nodes), max(nodes)], "elem": [min(ids), max(ids)]}, "nodes": len(nodes), "elements": len(elems),
            "bytes": len(data), "mesh": {}, "target": {}, "check": {}}


def new_part(pid, like, nodes, elems, secid=1, mid=1, distance=0.12, shell=False, **sug):
    data = fragment(pid, nodes, elems, secid, mid, shell)
    name = "fragment_%d.k" % pid
    row = {"path": "/new/%d" % pid, "name": "NEW_%d" % pid, "action": "add", "pid": pid, "why": "후보",
           "suggestion": dict({"like": "/old/%s" % like, "distance": distance, "deck_pid": like, "removed_in_deck": False, "basis": "시험"}, **sug),
           "fragment": frag_head(name, data, pid, nodes, elems, secid, mid)}
    return row, {name: data}


def make_plan(deck_bytes, pids, added, files, rows=None, maxima=(9999, 9999, 99, 99, 99), v2=None):
    parts = []
    for p in pids:
        r = {"pid": p, "name": "part %d" % p, "action": "keep", "why": "그대로", "mapping": "one_to_one", "members": []}
        r.update((rows or {}).get(p, {}))
        parts.append(r)
    plan = {"format": "stepforge-carryover-plan", "version": 1, "unit": "mm-t-s", "frame": "world",
            "deck": {"project_id": "x", "relpath": "deck.k", "sha256": sha(deck_bytes),
                     "max": dict(zip(("node", "elem", "pid", "secid", "mid"), maxima)), "unread_cards": []},
            "report_key": "0" * 64, "cad": {}, "floor_mm": 0.001, "summary": {}, "parts": parts, "added": added,
            "files": {n: {"sha256": sha(b), "bytes": len(b)} for n, b in files.items()}}
    if v2:
        plan["version"] = 2
        plan["deck"].update(deck_from="raw", includes=v2["includes"])
        for r in parts:
            r["deck"] = v2["places"][r["pid"]]
        plan["summary"] = {"actions": {"keep": len(parts)}, "added": len(added), "fields": 0, "fragments": len(files), "sections": 0, "failed": 0}
    return plan


def run_case(binary, name, deck_text, plan, files, opt="", extra=None, prefix=()):
    """(rc, 콘솔, 보고, 산출 줄들 또는 None)"""
    d = os.path.join(TMP, re.sub(r"[^A-Za-z0-9_.-]", "_", name))
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    for n, b in dict(files, **{"deck.k": deck_text.encode(), "plan.json": json.dumps(plan, ensure_ascii=False).encode(),
                               "a.yaml": ("model: deck.k\nplan: plan.json\noutput: out\n" + opt).encode()}, **(extra or {})).items():
        os.makedirs(os.path.dirname(os.path.join(d, n)) or d, exist_ok=True)
        with open(os.path.join(d, n), "wb") as f:
            f.write(b)
    p = subprocess.run([*prefix, binary, OP, "a.yaml"], cwd=d, capture_output=True, text=True, timeout=900, encoding="utf-8", errors="replace")
    rp, op = os.path.join(d, "out_carryover.json"), os.path.join(d, "out.k")
    rep = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
    out = open(op, encoding="utf-8", errors="surrogateescape").read().split("\n") if os.path.exists(op) else None
    return p.returncode, p.stdout + p.stderr, rep, out


def blocks(lines, prefix):
    """prefix 로 시작하는 키워드 블록들 — 주석을 뺀 줄(첫 *END 앞)"""
    out, cur = [], None
    for l in lines or []:
        if l.startswith("*"):
            if cur is not None:
                out.append(cur)
            cur = [l] if l.upper().startswith(prefix) else None
            if l.upper().startswith("*END"):
                break
        elif cur is not None and not l.startswith("$"):
            cur.append(l)
    return out


def bare(block):
    return [l for l in block if not l.startswith("$")]


def others(lines):
    """접촉 · 파트 세트 블록과 주석을 뺀 나머지 줄"""
    out, skip = [], False
    for l in lines:
        if l.startswith("*"):
            skip = l.upper().startswith(("*CONTACT_", "*SET_PART"))
        if not skip and not l.startswith("$"):
            out.append(l)
    return out


# N 은 y 로 붙은 자리(Q 와 닿음 · x 1~2 의 위) — B 처럼 Q 에 닿는다
def near(pid=10, like=1, x=1.0, y=1.0, base=1000):
    ns, es = cube(pid, x, base, base, y=y)
    return new_part(pid, like, ns, es)


def far(pid=10, like=1, base=1000, gap=5.0):
    return near(pid, like, 1.0, 1.0 + gap, base)


def go(binary, name, deck, *new, opt="new_part_contacts: inherit\n", rows=None, files=None, **kw):
    added, fs = [], dict(files or {})
    for row, f in new or [near()]:
        added.append(row)
        fs.update(f)
    text = deck.text()
    return run_case(binary, name, text, make_plan(text.encode(), deck.pids, added, fs, rows), fs, opt, **kw)


def contacts_of(rep, k=0):
    return (rep.get("added") or [{}])[k].get("contacts") or {}


def whats(rep, k=0):
    return [r["what"] for r in contacts_of(rep, k).get("review", [])]


def warned(rep, kind="new_part_no_contact"):
    return [w for w in rep.get("warnings", []) if w["kind"] == kind]


# ── A 기본값 ─────────────────────────────────────────────────────────────────
def part_a(b):
    print("A 기본 report — 덱은 그대로 · 말만")
    d = Deck()
    d.extra = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    rc, out, rep, base = go(b, "a1", d, opt="")
    rc2, _, rep2, same = go(b, "a2", d, opt="new_part_contacts: report\n")
    check("A-1 옵션 없음 = report — 산출 바이트가 같다", rc == 0 and rc2 == 0 and base and base == same, out[-300:])
    check("A-2 산출의 접촉은 원본 하나 그대로", blocks(base, "*CONTACT_") == [bare(d.extra)], blocks(base, "*CONTACT_"))
    c = contacts_of(rep)
    check("A-3 정책 report · 목록은 inheritable(CID 3 · 상대 PID 2) · inherited 는 비었다",
          rep["policy"].get("new_part_contacts") == "report" and c.get("inherited") == [] and len(c.get("inheritable", [])) == 1 and
          {k: c["inheritable"][0][k] for k in ("from", "to", "type", "other", "other_type", "how")} ==
          {"from": 3, "to": None, "type": "AUTOMATIC_SURFACE_TO_SURFACE", "other": 2, "other_type": "part", "how": "copy"}, c)
    check("A-4 닮은 옛 파트 PID · 거리를 싣는다", c.get("like_pid") == 1 and c.get("distance") == 0.12 and c.get("covered_by_all") is False, c)
    w = warned(rep)
    check("A-5 접촉이 하나도 없으면 [WARN] 한 줄(PID 10)", len(w) == 1 and w[0]["pid"] == 10 and "[WARN" in out and "하나도 없다" in out, (w, out[-400:]))
    line = next(i for i, l in enumerate(d.lines()) if l.startswith("*CONTACT_")) + 1
    check("A-6 원본 접촉의 줄(1-기반)", c["inheritable"][0]["line"] == line and c["inheritable"][0]["file"] is None, (c["inheritable"][0], line))
    for tag, y, want in (("A-7 값이 둘 밖", "new_part_contacts: yes\n", "report"), ("A-8 빈 값", "new_part_contacts:\n", "빈 값")):
        rc, out, rep, o = go(b, tag[:3], d, opt=y)
        check(tag + " 이면 rc 1 · 산출 없음", rc == 1 and o is None and want in out, out[-300:])
    d2 = Deck()
    rc, out, rep, o = go(b, "a9", d2, opt="")
    check("A-9 옛 파트에 접촉이 없으면 목록은 비고 경고는 남는다", rc == 0 and contacts_of(rep)["inheritable"] == [] and len(warned(rep)) == 1, contacts_of(rep))


# ── B 파트로 걸린 접촉 ───────────────────────────────────────────────────────
def part_b(b):
    print("B 파트로 걸린 접촉을 베낀다")
    ERODE = [fields(0, 1, 1)]
    TIE = [fields(2, "10.0", "10.0")]
    shapes = [
        ("s2s", dict(kind="AUTOMATIC_SURFACE_TO_SURFACE", a=1, b=2, sa=3, sb=3), (10, 2)),
        ("master", dict(kind="AUTOMATIC_NODES_TO_SURFACE", a=3, b=1, sa=3, sb=3), (3, 10)),
        ("all", dict(kind="AUTOMATIC_SURFACE_TO_SURFACE", a=1, b=0, sa=3, sb=5), (10, 0)),
        ("single", dict(kind="AUTOMATIC_SINGLE_SURFACE", a=1, b=0, sa=3, sb=0), (10, 0)),
        ("erode", dict(kind="ERODING_SURFACE_TO_SURFACE", a=1, b=2, sa=3, sb=3, opt=ERODE + [fields(2, "0.1")]), (10, 2)),
        ("tiebreak", dict(kind="AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", a=1, b=2, sa=3, sb=3, opt=TIE + [fields(1), "", fields(1, 2)]), (10, 2)),
    ]
    for name, kw, (na, nb) in shapes:
        for form, more in (("plain", {}), ("id", {"cid": 7}), ("mpp", {"mpp": True}), ("mpp_id", {"mpp": True, "cid": 7}), ("comma", {"comma": True, "cid": 7})):
            d = Deck()
            args = dict(kw, **more)
            src = contact(args.pop("kind"), args.pop("a"), args.pop("b"), args.pop("sa"), args.pop("sb"), **args)
            d.extra = contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 2, 3, 3, cid=40) + src
            want = bare(src)
            c1 = 1 + ("cid" in more) + ("mpp" in more)
            if "cid" in more:
                want[1] = "%10d%s" % (41, want[1][10:])
            if "comma" in more:
                want[c1] = ",".join([str(na), str(nb)] + want[c1].split(",")[2:])
            else:
                want[c1] = fields(na, nb) + want[c1][20:]
            rc, out, rep, o = go(b, "b_%s_%s" % (name, form), d)
            got = blocks(o, "*CONTACT_")
            inh = contacts_of(rep).get("inherited") or [{}]
            check("B %s · %s — 끝에 베낀 접촉 하나(글자째)" % (name, form),
                  rc == 0 and got == blocks(d.lines(), "*CONTACT_") + [want] and len(inh) == 1 and
                  inh[0].get("from") == (7 if "cid" in more else None) and inh[0].get("to") == (41 if "cid" in more else None) and not warned(rep),
                  (out[-300:], got[-1:], want, inh))
    # 접촉 밖의 줄은 report 와 같다
    d = Deck()
    d.extra = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    r1, r2 = go(b, "b_rest1", d, opt=""), go(b, "b_rest2", d)
    check("B-31 접촉 · 파트 세트 밖의 줄은 report 산출과 같다", others(r1[3]) == others(r2[3]))
    d = Deck(i10=True)
    d.extra = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    rc, out, rep, o = go(b, "b_i10", d)
    check("B-32 i10 덱", rc == 0 and len(blocks(o, "*CONTACT_")) == 2 and blocks(o, "*CONTACT_")[1][2][:20] == fields(10, 2), out[-300:])
    rc, out, rep, o = go(b, "b_far", Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)), far())
    check("B-33 상대가 멀어도 보통 접촉은 베낀다(사용자 결정 12-22)", rc == 0 and len(blocks(o, "*CONTACT_")) == 2, out[-300:])
    d = Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 1, 3, 3, cid=3))
    rc, out, rep, o = go(b, "b_self", d)
    check("B-34 옛 파트가 자신과 닿는 접촉은 양쪽 다 새 파트로", rc == 0 and blocks(o, "*CONTACT_")[1][2][:20] == fields(10, 10) and
          contacts_of(rep)["inherited"][0]["other"] == 10, contacts_of(rep))
    d = Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3) + ["$ 다음 블록의 머리말", "*DEFINE_CURVE", fields(5)])
    rc, out, rep, o = go(b, "b_tail", d)
    check("B-35 끝 주석(다음 블록의 머리말)은 베끼지 않는다", rc == 0 and sum("머리말" in l for l in o) == 1)
    d = Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3))
    text = d.text() + "\n".join(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 3, 3, 3, cid=90)) + "\n"
    row, fs = near()
    rc, out, rep, o = run_case(b, "b_end", text, make_plan(text.encode(), d.pids, [row], fs), fs, "new_part_contacts: inherit\n")
    check("B-36 *END 뒤의 접촉은 덱이 아니다", rc == 0 and [c["from"] for c in contacts_of(rep)["inherited"]] == [3], (out[-300:], contacts_of(rep)))


def part_b2(b):
    """덱 글자의 꼴 — CRLF · 바른 UTF-8 이 아닌 제목 · *PART_INERTIA 인 옛 파트 · 소문자 키워드"""
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3, title="KOREAN")
    d = Deck_with(pair)
    row, fs = near()
    raw = d.text().replace("KOREAN", "@@").replace("\n", "\r\n").encode().replace(b"@@", "접촉".encode("cp949"))
    dd = os.path.join(TMP, "b_crlf")
    os.makedirs(dd)
    for n, x in dict(fs, **{"deck.k": raw, "plan.json": json.dumps(make_plan(raw, d.pids, [row], fs)).encode(),
                            "a.yaml": b"model: deck.k\nplan: plan.json\noutput: out\nnew_part_contacts: inherit\n"}).items():
        open(os.path.join(dd, n), "wb").write(x)
    p = subprocess.run([b, OP, "a.yaml"], cwd=dd, capture_output=True)
    o = open(os.path.join(dd, "out.k"), "rb").read() if p.returncode == 0 else b""
    check("B-37 CRLF 덱 · CP949 제목 — 제목 바이트와 줄 끝이 그대로인 채 베낀다", p.returncode == 0 and
          o.count("접촉".encode("cp949") + b"\r\n") == 2 and o.count(b"\n") == o.count(b"\r\n"), p.stdout[-300:])
    d = Deck_with(["*PART_INERTIA", "part 5", fields(5, 1, 1), fields("0.0"), fields("1.0"), fields("0.0"), ""] +
                  contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 3, 3, cid=3))
    rc, out, rep, o = go(b, "b_inertia", d, near(like=5))
    check("B-38 옛 파트가 *PART_INERTIA — 덱에 있는 파트다", rc == 0 and len(blocks(o, "*CONTACT_")) == 2, (out[-300:], contacts_of(rep)))
    low = [pair[0].lower()] + pair[1:]
    rc, out, rep, o = go(b, "b_lower", Deck_with(low))
    check("B-39 소문자 키워드", rc == 0 and sum(l.startswith("*contact_") for l in o) == 2, (out[-300:], contacts_of(rep)))


def Deck_with(extra, **kw):
    d = Deck(**kw)
    d.extra = extra
    return d


# ── C 전체 접촉 ──────────────────────────────────────────────────────────────
def part_c(b):
    print("C 전체 접촉이 이미 품는다(규칙 1)")
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    ex = ["*SET_PART", fields(6), fields(3)]
    for tag, extra, covered in (
            ("C-1 단일면 SURFA 0", contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 0, 0, cid=1), True),
            ("C-2 AUTOMATIC_GENERAL SURFATYP 5", contact("AUTOMATIC_GENERAL", 0, 0, 5, 0, cid=1), True),
            ("C-3 면 대 면 양쪽 5", contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 0, 5, 5, cid=1), True),
            ("C-4 뺀 파트 세트(SURFATYP 6)", ex + contact("AUTOMATIC_SINGLE_SURFACE", 6, 0, 6, 0, cid=1), True),
            ("C-5 파트 대 전체(상대 쪽)", contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 0, 3, 5, cid=1), False),
            ("C-6 상자가 붙은 전체", contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0, cid=1, c1=card1(0, 0, 5, 0, 4, 0)), False),
            ("C-7 힘 재는 전체", contact("FORCE_TRANSDUCER_PENALTY", 0, 0, 5, 5, cid=1), False),
            ("C-8 묶는 전체 단일면", contact("AUTOMATIC_SINGLE_SURFACE_TIED", 0, 0, 5, 0, cid=1), False),
            ("C-13 면 대 면의 빈 SURFA · SURFB(0 0 0 0)", contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=1), False),
            ("C-14 면 대 면 — 한쪽만 전체", contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 3, 5, 3, cid=1), False),
            ("C-15 뺀 파트 세트가 새 파트도 뺀다(범위)", ["*SET_PART_LIST_GENERATE", fields(6), fields(3, 99)] +
             contact("AUTOMATIC_SINGLE_SURFACE", 6, 0, 6, 0, cid=1), False)):
        d = Deck_with(extra + pair)
        rc, out, rep, o = go(b, tag[:4], d)
        c = contacts_of(rep)
        n = len(blocks(o, "*CONTACT_"))
        ok = rc == 0 and c["covered_by_all"] is covered and n == (2 if covered else 3)
        if covered:
            ok = ok and c["inherited"] == [] and whats(rep) == ["covered_by_all"] and c["review"][0]["id"] == 3 and not warned(rep)
        check(tag + (" — 품는다 · 물려주지 않고 적는다" if covered else " — 전체가 아니다 · 짝 접촉은 베낀다"), ok, (n, c, out[-200:]))
    # 묶음은 전체 접촉이 대신하지 않는다(사용자 결정 12-22) — 닿을 때만 · 일반 접촉은 그대로 물려주지 않는다
    whole = contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0, cid=1)
    tied = contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=4)
    rc, out, rep, o = go(b, "c16", Deck_with(whole + pair + tied))
    c = contacts_of(rep)
    check("C-16 전체 + 일반 + 묶음 · 닿음 — 묶음만 베낀다", rc == 0 and c["covered_by_all"] is True and [(e["from"], e["to"]) for e in c["inherited"]] == [(4, 5)] and
          whats(rep) == ["covered_by_all"] and c["review"][0]["id"] == 3 and len(blocks(o, "*CONTACT_")) == 4 and blocks(o, "*CONTACT_")[3][2][:20] == fields(10, 2), c)
    rc, out, rep, o = go(b, "c17", Deck_with(whole + pair + tied), far())
    check("C-17 떨어지면 묶음도 베끼지 않는다", rc == 0 and contacts_of(rep)["inherited"] == [] and whats(rep) == ["covered_by_all", "tied_apart"], contacts_of(rep))
    rc, out, rep, o = go(b, "c18", Deck_with(whole + pair + tied), opt="")
    check("C-18 report 의 목록도 묶음만", rc == 0 and [e["from"] for e in contacts_of(rep)["inheritable"]] == [4] and len(blocks(o, "*CONTACT_")) == 3, contacts_of(rep))
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    rc, out, rep, o = go(b, "c19", Deck_with(whole + S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3) + contact("TIED_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=4)))
    cs = blocks(o, "*CONTACT_")
    check("C-19 일반 접촉과 묶음이 세트를 나눠 쓴다 — 세트를 베껴 묶음만 새 세트로", rc == 0 and [x[2][:10] for x in cs] == [fields(0), fields(5), fields(6)] and
          blocks(o, "*SET_PART") == [S5, [S5[0], fields(6), S5[2], fields(10)]], (cs, contacts_of(rep)))
    d = Deck_with(["*SET_PART", fields(6), fields(1)] + contact("AUTOMATIC_SINGLE_SURFACE", 6, 0, 6, 0, cid=1))
    rc, out, rep, o = go(b, "c12", d)
    check("C-12 옛 파트가 전체 접촉에서 빠져 있다 — 새 파트는 든다고 말하고 세트는 그대로", rc == 0 and contacts_of(rep)["covered_by_all"] is True and
          whats(rep) == ["part_set_exempt"] and blocks(o, "*SET_PART") == [["*SET_PART", fields(6), fields(1)]], contacts_of(rep))
    d = Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 0, 3, 5, cid=1))
    rc, out, rep, o = go(b, "c9", d, opt="")
    check("C-9 파트 대 전체의 전체 쪽에 들면 「하나도 없다」 는 아니다", rc == 0 and not warned(rep), rep.get("warnings"))
    d = Deck_with(contact("FORCE_TRANSDUCER_PENALTY", 0, 0, 5, 0, cid=1))
    rc, out, rep, o = go(b, "c10", d, opt="")
    check("C-10 힘 재는 카드는 접촉이 아니다 — 경고가 남는다", rc == 0 and len(warned(rep)) == 1, rep.get("warnings"))
    d = Deck_with(contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0, cid=1) + ["*MAT_SPOTWELD", fields(9, "7.8e-9", "2.1e5", "0.3")])
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    rc, out, rep, o = go(b, "c11", d, new_part(10, 1, ns, es, mid=9), opt="")
    check("C-11 점용접 재질 파트는 「모든 파트」 에서 빠진다(Vol_I 주석 2)", rc == 0 and contacts_of(rep)["covered_by_all"] is False and len(warned(rep)) == 1,
          (rc, out[-300:], contacts_of(rep)))


# ── D 파트 세트 ──────────────────────────────────────────────────────────────
def part_d(b):
    print("D 파트 세트")
    S5 = ["*SET_PART_LIST_TITLE", "abc, set", fields(5), fields(1, 3)]
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3)
    curve = ["*DEFINE_CURVE", fields(5), fields(1, 5)]
    # 접촉만 쓴다 → 제자리에 더한다. 그 번호를 멤버 · 곡선 · 절점 세트가 써도 세트를 쓰는 것이 아니다
    for tag, more in (("D-1 접촉만", []), ("D-2 같은 번호의 곡선 · 제어 카드 · 이력", curve + ["*CONTROL_TERMINATION", fields("5.0"), "*CONTROL_SHELL", fields(20, 5, 5)] +
                                       ["*DATABASE_GLSTAT", fields("5.0")])):
        d = Deck_with(S5 + pair + more)
        rc, out, rep, o = go(b, tag[:3], d)
        inh = contacts_of(rep)["inherited"]
        check(tag + " — 세트에 PID 를 더한다", rc == 0 and blocks(o, "*SET_PART") == [S5 + [fields(10)]] and blocks(o, "*CONTACT_") == [bare(pair)] and
              len(inh) == 1 and inh[0]["how"] == "set_add" and inh[0]["set"] == 5 and inh[0]["new_set"] is None and inh[0]["to"] == 3 and not warned(rep),
              (blocks(o, "*SET_PART"), inh, out[-300:]))
    # 다른 카드가 쓴다 → 베껴서 접촉만 옮긴다
    users = [("감쇠", ["*DAMPING_PART_MASS_SET", fields(5, 1)]), ("초기 속도(STYP 1)", ["*INITIAL_VELOCITY_GENERATION", fields(5, 1), fields(0)]),
             ("CONTROL_SHELL PSNFAIL", ["*CONTROL_SHELL", "", "", "", fields(1, 1, 5)]), ("IMSCL < 0", ["*CONTROL_TIMESTEP", "", fields("0.0", 0, -5)]),
             ("세트의 세트", ["*SET_PART_ADD", fields(8), fields(5)]), ("D3PART", ["*DATABASE_BINARY_D3PART", fields("1.0", 0, 0, 0, 5)]),
             ("질량 얹기", ["*ELEMENT_MASS_PART_SET", "%8d%16.4f" % (5, 1.0)]), ("파트 옮기기(8 칸)", ["*DEFINE_FRICTION_SCALING", "%8d%8d" % (1, 5)])]
    for k, (nm, more) in enumerate(users):
        d = Deck_with(S5 + pair + more)
        rc, out, rep, o = go(b, "d_user%d" % k, d)
        inh = contacts_of(rep)["inherited"]
        new_sid = 9 if k == 4 else 6
        want = [S5[0], S5[1], fields(new_sid), S5[3], fields(10)]
        got = [x for x in blocks(o, "*SET_PART") if "_ADD" not in x[0]]
        check("D-3 %s 도 쓴다 — 세트를 베껴 접촉이 가리킨다" % nm, rc == 0 and got == [S5, want] and
              blocks(o, "*CONTACT_")[0][2][:20] == fields(new_sid, 2) and len(blocks(o, "*CONTACT_")) == 1 and inh[0]["how"] == "set_copy" and
              inh[0]["set"] == 5 and inh[0]["new_set"] == new_sid, (got, inh, out[-300:]))
    # 범위 세트
    G = ["*SET_PART_LIST_GENERATE", fields(5), fields(1, 1)]
    d = Deck_with(G + pair)
    rc, out, rep, o = go(b, "d4", d)
    check("D-4 범위(_GENERATE) — PID PID 짝을 더한다", rc == 0 and blocks(o, "*SET_PART") == [G + [fields(10, 10)]], (blocks(o, "*SET_PART"), out[-300:]))
    d = Deck_with(["*SET_PART_LIST_GENERATE", fields(5), fields(1, 99)] + pair)
    rc, out, rep, o = go(b, "d5", d)
    check("D-5 범위가 이미 새 PID 를 품으면 아무것도 하지 않는다 · 경고 없음", rc == 0 and blocks(o, "*SET_PART") == blocks(d.lines(), "*SET_PART") and
          contacts_of(rep)["inherited"] == [] and not warned(rep), contacts_of(rep))
    # 더할 수 없는 꼴
    for tag, extra in (("D-6 _ADD", ["*SET_PART_LIST", fields(7), fields(1), "*SET_PART_ADD", fields(5), fields(7)]),
                       ("D-7 _COLUMN", ["*SET_PART_COLUMN", fields(5), fields(1), fields(3)])):
        d = Deck_with(extra + pair)
        rc, out, rep, o = go(b, tag[:3], d)
        check(tag + " — 짓지 않고 review", rc == 0 and blocks(o, "*SET_PART") == blocks(d.lines(), "*SET_PART") and whats(rep) == ["part_set"] and len(warned(rep)) == 1,
              contacts_of(rep))
    # 한 세트를 두 접촉이 — 묶음은 닿지 않아 받지 않는다 → 베껴서 보통 접촉만
    d = Deck_with(S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3) + contact("TIED_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=4))
    rc, out, rep, o = go(b, "d8", d, far())
    cs = blocks(o, "*CONTACT_")
    check("D-8 닿지 않는 묶음도 그 세트를 쓴다 — 세트를 베껴 보통 접촉만 새 세트로", rc == 0 and cs[0][2][:10] == fields(6) and cs[1][2][:10] == fields(5) and
          "tied_apart" in whats(rep), (cs, contacts_of(rep)))
    d = Deck_with(S5 + contact("AUTOMATIC_SINGLE_SURFACE", 5, 0, 2, 0, cid=3) + contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 5, 3, 2, cid=4))
    rc, out, rep, o = go(b, "d9", d)
    check("D-9 한 세트를 쓰는 접촉 둘이 다 받으면 세트에 한 번만 더한다", rc == 0 and blocks(o, "*SET_PART") == [S5 + [fields(10)]] and
          sorted(c["from"] for c in contacts_of(rep)["inherited"]) == [3, 4], (blocks(o, "*SET_PART"), contacts_of(rep)))
    d = Deck_with(S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3))
    rc, out, rep, o = go(b, "d10", d)
    check("D-10 한쪽은 파트 · 다른 쪽은 그 파트가 든 세트 — 베끼고 더한다", rc == 0 and blocks(o, "*SET_PART") == [S5 + [fields(10)]] and
          [x[2][:20] for x in blocks(o, "*CONTACT_")] == [fields(1, 5), fields(10, 5)], contacts_of(rep))
    d = Deck_with(S5 + pair + ["*SET_NODE_LIST", fields(30), fields(1, 2)])
    d.extra += ["*DAMPING_PART_MASS_SET", fields(5, 1)]
    rc, out, rep, o = go(b, "d11", d)
    check("D-11 새 SID 는 모든 종류 세트의 최대 위", rc == 0 and contacts_of(rep)["inherited"][0]["new_set"] == 31, contacts_of(rep))
    rc, out, rep, o = go(b, "d12", Deck_with(S5 + pair + ["*DAMPING_PART_MASS_SET", fields(5, 1)]), opt="")
    c = contacts_of(rep)["inheritable"]
    check("D-12 report 는 번호를 내지 않고 할 일만 적는다", rc == 0 and c[0]["how"] == "set_copy" and c[0]["new_set"] is None and c[0]["to"] is None and
          len(blocks(o, "*SET_PART")) == 1, c)


# ── E 묶음 접촉 ──────────────────────────────────────────────────────────────
def part_e(b):
    print("E 묶음 접촉 — 닿을 때만")
    tied = contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    # 새 파트 모서리 0.5 · 5 % = 0.025
    for tag, gap, copied in (("E-1 닿음", 0.0, True), ("E-2 틈 0.02(5 % 안)", 0.02, True), ("E-3 틈 0.03(5 % 밖)", 0.03, False)):
        rc, out, rep, o = go(b, tag[:3], Deck_with(tied), far(gap=gap))
        n = len(blocks(o, "*CONTACT_"))
        check(tag, rc == 0 and n == (2 if copied else 1) and (whats(rep) == [] if copied else whats(rep) == ["tied_apart"] and len(warned(rep)) == 1), contacts_of(rep))
    # 옛 파트가 상대와 0.2 떨어져 묶였으면 그만큼까지
    for tag, gap, copied in (("E-4 옛 파트의 틈 0.2 · 새 파트 0.2", 0.2, True), ("E-5 옛 파트의 틈 0.2 · 새 파트 0.21", 0.21, False)):
        rc, out, rep, o = go(b, tag[:3], Deck_with(tied, places=((1, -0.2), (2, 1.0), (3, 9.0))), far(gap=gap))
        check(tag, rc == 0 and (len(blocks(o, "*CONTACT_")) == 2) is copied, contacts_of(rep))
    # 상대가 전체 · 세그먼트 세트 · 절점 세트 · 파트 세트
    probe = Deck()
    qn = [n for n in probe.of[2][0] if abs(probe.nodes[n][1] - 1.0) < 1e-9]                     # Q 의 y = 1 면 절점
    q0 = min(qn)
    seg = ["*SET_SEGMENT", fields(20), fields(q0, q0 + 1, q0 + 10, q0 + 9)]
    tgt = [("E-6 전체", [], card1(1, 0, 3, 5), "TIED_SURFACE_TO_SURFACE"), ("E-7 세그먼트 세트", seg, card1(1, 20, 3, 0), "TIED_SURFACE_TO_SURFACE"),
           ("E-8 절점 세트", ["*SET_NODE_LIST", fields(20), fields(*qn[:4])], card1(20, 1, 4, 3), "TIED_NODES_TO_SURFACE"),
           ("E-9 파트 세트", ["*SET_PART_LIST", fields(20), fields(2, 3)], card1(1, 20, 3, 2), "TIED_SURFACE_TO_SURFACE")]
    for tag, extra, c1, kind in tgt:
        d = Deck_with(extra + contact(kind, 0, 0, 0, 0, cid=3, c1=c1))
        r1, r2 = go(b, tag[:3] + "n", d), go(b, tag[:3] + "f", d, far(gap=0.5))
        check(tag + " — 닿으면 베끼고 떨어지면 review", r1[0] == 0 and len(blocks(r1[3], "*CONTACT_")) == 2 and len(blocks(r2[3], "*CONTACT_")) == 1 and
              "tied_apart" in whats(r2[2]), (r1[1][-200:], contacts_of(r1[2]), contacts_of(r2[2])))
    # 닮은 옛 파트도 상대다 — 전체를 상대로 묶는 접촉 · 옛 파트를 이름으로 건 상대. 옛 파트에만 닿는 자리(x -1 ~ 0)
    r1, r2 = (go(b, "e14%d" % k, Deck_with(contact("TIED_SURFACE_TO_SURFACE", 1, 0, 3, 5, cid=3)), near(x=x, y=0.0)) for k, x in enumerate((-1.0, -2.0)))
    check("E-14 전체를 상대로 묶을 때 닮은 옛 파트에 닿으면 닿은 것이다 · 떨어지면 아니다", r1[0] == 0 and len(blocks(r1[3], "*CONTACT_")) == 2 and
          len(blocks(r2[3], "*CONTACT_")) == 1 and whats(r2[2]) == ["tied_apart"], (contacts_of(r1[2]), contacts_of(r2[2])))
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    r1, r2 = (go(b, "e15%d" % k, Deck_with(S5 + contact("TIED_SURFACE_TO_SURFACE", 5, 1, 2, 3, cid=3)), near(x=x, y=0.0)) for k, x in enumerate((-1.0, -2.0)))
    check("E-15 옛 파트가 든 세트를 옛 파트에 묶는 접촉 — 옛 파트에 닿을 때만 세트에 든다", r1[0] == 0 and
          sorted(c["how"] for c in contacts_of(r1[2])["inherited"]) == ["copy", "set_add"] and
          blocks(r2[3], "*SET_PART") == [S5] and "tied_apart" in whats(r2[2]), (contacts_of(r1[2]), contacts_of(r2[2])))
    d = Deck_with(["*SET_PART_LIST", fields(5), fields(1, 2)] + contact("TIED_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3), places=((1, -0.2), (2, 1.0), (3, 9.0)))
    rc, out, rep, o = go(b, "e16", d, far(gap=0.2))
    check("E-16 상대 세트에 옛 파트 자신이 들어도 옛 파트의 거리는 다른 파트까지(0.2)로 잰다", rc == 0 and len(blocks(o, "*CONTACT_")) == 2, contacts_of(rep))
    # 이 계획이 상대를 옮긴 뒤의 자리로 잰다
    mv = {2: {"action": "transform", "transform": [1, 0, 0, 0, 0, 1, 0, 5.0, 0, 0, 1, 0, 0, 0, 0, 1], "translation": [0, 5.0, 0], "rotation_deg": 0.0}}
    r1, r2 = go(b, "e10n", Deck_with(tied), near(), rows=mv), go(b, "e10f", Deck_with(tied), far(gap=5.0), rows=mv)
    check("E-10 상대를 옮기는 계획 — 옮긴 뒤의 자리로 잰다", r1[0] == 0 and len(blocks(r1[3], "*CONTACT_")) == 1 and len(blocks(r2[3], "*CONTACT_")) == 2,
          (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))
    ns, es = cube(2, 1.0, 2000, 2000, y=5.0)
    data = fragment(2, ns, es)
    rm = {2: {"action": "remesh", "fragment": frag_head("fragment_2.k", data, 2, ns, es)}}
    r1 = go(b, "e11n", Deck_with(tied), near(), rows=rm, files={"fragment_2.k": data})
    r2 = go(b, "e11f", Deck_with(tied), far(gap=5.0), rows=rm, files={"fragment_2.k": data})
    check("E-11 상대를 바꿔 넣는 계획 — 새 조각의 겉면으로 잰다", r1[0] == 0 and len(blocks(r1[3], "*CONTACT_")) == 1 and len(blocks(r2[3], "*CONTACT_")) == 2,
          (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))
    d = Deck_with(contact("SPOTWELD", 1, 2, 3, 3, cid=3))
    rc, out, rep, o = go(b, "e12", d, far())
    check("E-12 *CONTACT_SPOTWELD 도 묶음이다", rc == 0 and len(blocks(o, "*CONTACT_")) == 1 and whats(rep) == ["tied_apart"], contacts_of(rep))
    # 모서리끼리만 가까운 자리(꼭짓점 · 면 거리로는 못 잡는다) — 대각선으로 놓인 정육면체
    rc, out, rep, o = go(b, "e13", Deck_with(tied), near(x=2.01, y=1.01))
    check("E-13 모서리와 모서리 사이 0.0141(5 % 안)", rc == 0 and len(blocks(o, "*CONTACT_")) == 2, contacts_of(rep))


# ── F 옮길 수 없는 것 ────────────────────────────────────────────────────────
def part_f(b):
    print("F 옮길 수 없는 것은 review")
    probe = Deck()
    b_nodes = probe.of[1][0]
    q_nodes = probe.of[2][0]
    seg = lambda sid, n: ["*SET_SEGMENT", fields(sid), fields(n, n + 1, n + 4, n + 3)]
    d = Deck_with(seg(20, b_nodes[0]) + seg(21, q_nodes[0]) + contact("TIED_SURFACE_TO_SURFACE", 20, 21, 0, 0, cid=8) +
                  ["*SET_SEGMENT", fields(23), fields(b_nodes[0], b_nodes[1], q_nodes[1], q_nodes[0])] + contact("AUTOMATIC_SURFACE_TO_SURFACE", 23, 3, 0, 3, cid=12) +
                  contact("AUTOMATIC_SURFACE_TO_SURFACE", 20, 2, 0, 3, cid=9) + contact("AUTOMATIC_SURFACE_TO_SURFACE", 21, 3, 0, 3, cid=10) +
                  ["*SET_NODE_LIST", fields(22), fields(*b_nodes[:3])] + contact("TIED_NODES_TO_SURFACE", 22, 2, 4, 3, cid=11))
    rc, out, rep, o = go(b, "f1", d)
    c = contacts_of(rep)
    check("F-1 세그먼트 · 절점 세트 접촉 — 옛 파트의 면 · 절점이 든 것만(CID 8 · 9 · 11 — 네 절점 다 옛 파트 것)", rc == 0 and
          [(r["what"], r["id"]) for r in c["review"]] == [("tied_segment", 8), ("segment", 9), ("tied_node_set", 11)] and
          blocks(o, "*CONTACT_") == blocks(d.lines(), "*CONTACT_") and len(warned(rep)) == 1, c)
    beam = ["*SECTION_BEAM", fields(7, 9), "", "*MAT_SPOTWELD", fields(7, "7.8e-9", "2.1e5", "0.3"), "*PART"] + part_lines(7, 7, 7) + \
           ["*ELEMENT_BEAM", "%8d%8d%8d%8d%8d" % (900, 7, b_nodes[0], q_nodes[0], 0)]
    cnrb = ["*SET_NODE_LIST", fields(30), fields(b_nodes[1], q_nodes[1]), "*CONSTRAINED_NODAL_RIGID_BODY", fields(77, 0, 30)]
    d = Deck_with(beam + cnrb + ["*CONSTRAINED_SPOTWELD", fields(b_nodes[2], q_nodes[2], "1.0", "1.0"), "*CONSTRAINED_EXTRA_NODES_SET", fields(3, 30)])
    d.pids.append(7)
    rc, out, rep, o = go(b, "f2", d)
    w = set(whats(rep))
    check("F-2 연결 — CNRB · 점용접 구속 · 강체에 더한 절점", rc == 0 and {"cnrb", "spotweld_constraint", "extra_nodes"} <= w, (rc, out[-400:], w))
    check("F-3 연결은 덱에 짓지 않는다", rc == 0 and blocks(o, "*CONSTRAINED_") == blocks(d.lines(), "*CONSTRAINED_"))
    d = Deck_with(["*CONSTRAINED_RIGID_BODIES", fields(1, 2)])
    rc, out, rep, o = go(b, "f4", d)
    check("F-4 강체 묶음", rc == 0 and whats(rep) == ["rigid_merge"], (out[-300:], contacts_of(rep)))
    d = Deck_with(contact("FORCE_TRANSDUCER_PENALTY", 1, 0, 3, 0, cid=5))
    rc, out, rep, o = go(b, "f5", d)
    check("F-5 힘 재는 카드 — 베끼지 않고 review", rc == 0 and whats(rep) == ["force_transducer"] and len(blocks(o, "*CONTACT_")) == 1, contacts_of(rep))
    d = Deck_with(["*PARAMETER", "I        p1         1"] + contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=5, c1=fields("&p1", 2, 3, 3)) +
                  contact("INTERIOR", 1, 0, 0, 0))
    rc, out, rep, o = go(b, "f6", d)
    check("F-6 매개변수 Card 1 · 꼴이 다른 접촉 — 읽지 못했다고 말한다(전체로 오인하지 않는다)", rc == 0 and whats(rep).count("contact_unread") == 2 and
          contacts_of(rep)["covered_by_all"] is False and len(blocks(o, "*CONTACT_")) == 2, (rc, out[-400:], contacts_of(rep)))
    d = Deck_with(["*CONTACT_FEM_PERI_TIE_BREAK_ID", fields(5, 2, 3, "1.000e+08", "2.0e+20"), fields(1, 4, 3, "1.000e+08", "2.0e+20")])
    rc, out, rep, o = go(b, "f8", d)
    check("F-8 *CONTACT_FEM_PERI_TIE_BREAK — 둘째 줄을 Card 1 로 읽지 않는다", rc == 0 and whats(rep) == ["contact_unread"] and len(blocks(o, "*CONTACT_")) == 1,
          (rc, out[-300:], contacts_of(rep)))
    d = Deck_with(["*SET_PART_LIST_GENERAL", fields(5), fields("ALL")] + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3))
    rc, out, rep, o = go(b, "f7", d)
    check("F-7 풀 수 없는 파트 세트 — 옛 파트가 드는지 모른다고 말한다", rc == 0 and whats(rep) == ["part_set"], (rc, out[-300:], contacts_of(rep)))


# ── G 새 파트 둘 · 지워지는 상대 · 근거 없음 ─────────────────────────────────
def part_g(b):
    print("G 새 파트 둘 · 지워지는 상대 · 근거 없음")
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    n1, n2 = near(10, 1, 1.0, 1.0, 1000), near(11, 1, 2.0, 1.0, 2000)
    rc, out, rep, o = go(b, "g1", Deck_with(pair), n1, n2)
    check("G-1 새 파트 둘이 저마다 물려받고(CID 4 · 5) 서로 닿는 것은 review", rc == 0 and [x[1][:10] + x[2][:20] for x in blocks(o, "*CONTACT_")] ==
          [fields(3, 1, 2), fields(4, 10, 2), fields(5, 11, 2)] and whats(rep, 0) == ["new_parts_touch"] and whats(rep, 1) == ["new_parts_touch"],
          (blocks(o, "*CONTACT_"), contacts_of(rep), out[-300:]))
    rc, out, rep, o = go(b, "g2", Deck_with(pair), n1, near(11, 1, 4.0, 1.0, 2000))
    check("G-2 떨어진 새 파트 둘은 말하지 않는다", rc == 0 and whats(rep, 0) == [] and whats(rep, 1) == [], contacts_of(rep))
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    rc, out, rep, o = go(b, "g3", Deck_with(S5 + contact("AUTOMATIC_SINGLE_SURFACE", 5, 0, 2, 0, cid=3)), n1, n2)
    check("G-3 둘 다 드는 단일면 세트면 서로 닿아도 접촉이 있다 — 한 줄에 둘을 더한다", rc == 0 and blocks(o, "*SET_PART") == [S5 + [fields(10, 11)]] and
          whats(rep, 0) == [] and whats(rep, 1) == [], (blocks(o, "*SET_PART"), contacts_of(rep)))
    d = Deck_with(["*SET_PART_LIST", fields(5), fields(1), "*SET_PART_LIST", fields(6), fields(1, 2)] +
                  contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 3, 2, 3, cid=3) + contact("TIED_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=4))
    rc, out, rep, o = go(b, "g4", d, n1, near(11, 1, 1.0, 7.0, 2000))
    cs, st = blocks(o, "*CONTACT_"), blocks(o, "*SET_PART")
    check("G-4 새 파트마다 받는 접촉이 다르면 접촉마다 제 세트를 베낀다", rc == 0 and len(st) == 4 and
          {tuple(x[2:]) for x in st[2:]} == {(fields(1), fields(10, 11)), (fields(1), fields(10))} and
          dict((x[1], x[2:]) for x in st)[cs[0][2][:10]] == [fields(1), fields(10, 11)] and
          dict((x[1], x[2:]) for x in st)[cs[1][2][:10]] == [fields(1), fields(10)], (cs, st, contacts_of(rep), out[-300:]))
    # 지워지는 상대 — 접촉이 가리키는 PID 의 delete 는 계획 전체가 거절된다(11-07 결정). 보고에는 그 까닭이 새 파트 줄에도 실린다
    rc, out, rep, o = go(b, "g5", Deck_with(pair), rows={2: {"action": "delete"}})
    c = contacts_of(rep)
    check("G-5 상대를 지우는 계획 — 거절 · 새 파트 줄에 other_deleted", rc == 1 and o is None and whats(rep) == ["other_deleted"] and
          c["inherited"] == [] and c["inheritable"] == [], (rc, c))
    for tag, sug, rows in (("G-6 deck_pid 가 null", {"deck_pid": None}, None), ("G-7 옛 파트가 덱에서 지워졌다", {"removed_in_deck": True}, None),
                           ("G-8 deck_pid 가 덱에 없다", {"deck_pid": 88}, None)):
        ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
        rc, out, rep, o = go(b, tag[:3], Deck_with(pair), new_part(10, 1, ns, es, **sug), rows=rows)
        check(tag + " — 물려받지 않는다 · 경고", rc == 0 and whats(rep) == ["no_basis"] and len(blocks(o, "*CONTACT_")) == 1 and len(warned(rep)) == 1, contacts_of(rep))
    d = Deck_with(pair)
    rows = {1: {"action": "delete"}}
    d.extra = contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 2, 3, 3, cid=3)
    rc, out, rep, o = go(b, "g9", d, rows=rows)
    check("G-9 이 계획이 옛 파트를 지운다 — 근거가 없다", rc == 0 and whats(rep) == ["no_basis"], (out[-300:], contacts_of(rep)))
    row, _ = near()
    row.pop("pid")
    row["fragment"], row["why"] = None, "닮은 옛 파트가 없다"
    d = Deck_with(pair)
    text = d.text()
    rc, out, rep, o = run_case(b, "g10", text, make_plan(text.encode(), d.pids, [row], {}), {}, "new_part_contacts: inherit\n")
    check("G-10 계획이 새 파트를 막았다 — 접촉 칸이 없고 덱은 원본 그대로", rc == 0 and "contacts" not in rep["added"][0] and "\n".join(o) == text and not warned(rep), rep.get("added"))
    # 셸 새 파트 — 판의 면으로 잰다
    ns = {1000 + i + 3 * j: (1.0 + i * 0.5, 1.0, j * 0.5) for j in range(3) for i in range(3)}
    es = [(1000 + i + 2 * j, 10, [1000 + i + 3 * j, 1001 + i + 3 * j, 1004 + i + 3 * j, 1003 + i + 3 * j]) for j in range(2) for i in range(2)]
    d = Deck_with(contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3) + ["*SECTION_SHELL", fields(5, 2), fields("0.1", "0.1", "0.1", "0.1")])
    rc, out, rep, o = go(b, "g11", d, new_part(10, 1, ns, es, secid=5, shell=True))
    check("G-11 셸 새 파트가 상대 면에 놓였다 — 묶음도 베낀다", rc == 0 and len(blocks(o, "*CONTACT_")) == 2, (out[-300:], contacts_of(rep)))


# ── H 인클루드 ───────────────────────────────────────────────────────────────
def place_of(deck, pid):
    ns, es = deck.of[pid]
    return {"node": [ns[0], ns[-1]], "node_count": len(ns), "elem": [es[0], es[-1]], "elem_count": len(es), "contiguous": True, "secid": 1, "mid": 1}


def include_case(b, name, main_extra, inc_lines, opt="new_part_contacts: inherit\n"):
    d = Deck()
    d.extra = main_extra + ["*INCLUDE", "inc/c.k"]
    inc = ("\n".join(["*KEYWORD"] + inc_lines + ["*END"]) + "\n").encode()
    row, fs = near()
    text = d.text()
    v2 = {"includes": [{"relpath": "inc/c.k", "sha256": sha(inc)}], "places": {p: place_of(d, p) for p in d.pids}}
    r = run_case(b, name, text, make_plan(text.encode(), d.pids, [row], fs, v2=v2), fs, opt, extra={"inc/c.k": inc})
    same = open(os.path.join(TMP, name, "inc", "c.k"), "rb").read() == inc
    return r + (d, same)


def part_h(b):
    print("H 인클루드 — 주 덱만 고친다(§52.5)")
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=60)
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    rc, out, rep, o, d, same = include_case(b, "h1", [], pair)
    inh = contacts_of(rep).get("inherited") or [{}]
    got = blocks(o, "*CONTACT_")
    check("H-1 인클루드 안의 접촉 — 베낀 것은 주 덱에(CID 는 닫힘 전체의 최대 위)", rc == 0 and same and len(got) == 1 and got[0][1][:10] + got[0][2][:20] == fields(61, 10, 2) and
          inh[0].get("file") == "inc/c.k" and inh[0].get("line") == 2, (out[-400:], got, inh))
    rc, out, rep, o, d, same = include_case(b, "h2", contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3), S5)
    c = contacts_of(rep)
    check("H-2 접촉은 주 덱 · 세트는 인클루드(접촉만 쓴다) — 세트를 주 덱에 베껴 가리킨다 · 인클루드는 그대로", rc == 0 and same and whats(rep) == [] and
          blocks(o, "*SET_PART") == [[S5[0], fields(6), S5[2], fields(10)]] and blocks(o, "*CONTACT_")[0][2][:20] == fields(6, 2) and
          (c["inherited"][0]["how"], c["inherited"][0]["set"], c["inherited"][0]["new_set"]) == ("set_copy", 5, 6) and not warned(rep), (out[-300:], c))
    rc, out, rep, o, d, same = include_case(b, "h2r", contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3), S5, opt="")
    check("H-2b report 의 목록도 같은 셈(set_copy) · 덱은 그대로", rc == 0 and same and [e["how"] for e in contacts_of(rep)["inheritable"]] == ["set_copy"] and
          not blocks(o, "*SET_PART"), contacts_of(rep))
    rc, out, rep, o, d, same = include_case(b, "h2i", [], S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3))
    check("H-2c 접촉도 세트도 인클루드에 — review include_contact · 짓지 않는다", rc == 0 and same and whats(rep) == ["include_contact"] and
          not blocks(o, "*SET_PART") and len(warned(rep)) == 1, contacts_of(rep))
    rc, out, rep, o, d, same = include_case(b, "h3", S5 + ["*DAMPING_PART_MASS_SET", fields(5, 1)], contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3))
    check("H-3 새 세트를 가리켜야 할 접촉이 인클루드에 — review include_contact · 세트도 짓지 않는다", rc == 0 and same and whats(rep) == ["include_contact"] and
          blocks(o, "*SET_PART") == [S5], (out[-300:], contacts_of(rep)))
    rc, out, rep, o, d, same = include_case(b, "h4", contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3) + ["*DAMPING_PART_MASS_SET", fields(5, 1)], S5)
    check("H-4 세트는 인클루드 · 접촉은 주 덱 · 감쇠도 쓴다 — 주 덱에 베낀다", rc == 0 and same and blocks(o, "*SET_PART") == [[S5[0], fields(6), S5[2], fields(10)]] and
          blocks(o, "*CONTACT_")[0][2][:10] == fields(6), (out[-300:], blocks(o, "*SET_PART")))
    rc, out, rep, o, d, same = include_case(b, "h5", S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3), ["*DAMPING_PART_MASS_SET", fields(5, 1)])
    check("H-5 세트를 쓰는 카드가 인클루드에 있어도 본다 — 베낀다", rc == 0 and same and contacts_of(rep)["inherited"][0]["how"] == "set_copy", contacts_of(rep))
    rc, out, rep, o, d, same = include_case(b, "h6", [], contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 0, 0, cid=1), opt="")
    check("H-6 전체 접촉이 인클루드에 있어도 품는다", rc == 0 and same and contacts_of(rep)["covered_by_all"] is True and not warned(rep), contacts_of(rep))


def part_i(b):
    print("I 거절되는 계획 · 다른 처리와 함께")
    pair = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    d = Deck_with(pair)
    rows = {2: {"action": "transform", "transform": [1, 0, 0, 5.0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1], "translation": [4.0, 0, 0], "rotation_deg": 0.0}}
    rc, out, rep, o = go(b, "i1", d, rows=rows)
    c = contacts_of(rep)
    check("I-1 거절이면 물려받은 것은 없고 목록만(inheritable) · 새 번호 없음", rc == 1 and o is None and c["inherited"] == [] and
          [e["to"] for e in c["inheritable"]] == [None] and rep["policy"]["new_part_contacts"] == "inherit", (rc, c))
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    bad = [(e, p, [n[4], n[5], n[6], n[7], n[0], n[1], n[2], n[3]]) if k == 0 else (e, p, n) for k, (e, p, n) in enumerate(es)]
    rc, out, rep, o = go(b, "i2", d, new_part(10, 1, ns, bad))
    c = contacts_of(rep)
    check("I-2 품질 관문에서 멈춰도 같다 — inherited 를 inheritable 로 되돌린다", rc == 1 and o is None and c["inherited"] == [] and
          [(e["from"], e["to"]) for e in c["inheritable"]] == [(3, None)], (rc, out[-300:], c))
    ns2, es2 = cube(3, 9.0, 3000, 3000)
    data = fragment(3, ns2, es2)
    rows = {3: {"action": "remesh", "fragment": frag_head("fragment_3.k", data, 3, ns2, es2)}, 1: {}}
    r3 = [n for n in d.of[3][0]][:4]
    d = Deck_with(["*SET_NODE_LIST", fields(40), fields(*r3), "*SET_PART_LIST", fields(5), fields(1)] +
                  contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3) + ["*BOUNDARY_SPC_SET", fields(40, 0, 1, 1, 1)])
    rc, out, rep, o = go(b, "i3", d, rows=rows, files={"fragment_3.k": data}, opt="rebind: geometric\nnew_part_contacts: inherit\n")
    check("I-3 geometric 재결속과 함께 — 절점 세트와 파트 세트를 한 번에 고친다", rc == 0 and rep.get("rebind") and blocks(o, "*SET_PART")[0][-1] == fields(10),
          (rc, out[-500:]))


def main():
    global TMP
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    TMP = tempfile.mkdtemp(prefix="npc_")
    try:
        for f in (part_a, part_b, part_b2, part_c, part_d, part_e, part_f, part_g, part_h, part_i):
            try:
                f(b)
            except Exception as e:   # 한 묶음이 터져도 나머지를 본다
                check("%s 가 예외 없이 돈다" % f.__name__, False, repr(e))
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("FAIL", f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
