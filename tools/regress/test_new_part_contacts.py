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
import struct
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
    """사람이 볼 것의 낱말 — 닿은 이웃(old_part_touch)은 거의 모든 사례에 나와 따로 본다(touches)"""
    return [r["what"] for r in contacts_of(rep, k).get("review", []) if r["what"] != "old_part_touch"]


def touches(rep, k=0):
    """닿았는데 함께 받는 접촉이 없는 옛 PID"""
    return sorted(r["other"] for r in contacts_of(rep, k).get("review", []) if r["what"] == "old_part_touch")


def why_of(rep, what, k=0):
    return [r["why"] for r in contacts_of(rep, k).get("review", []) if r["what"] == what]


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
    inh = contacts_of(rep)["inherited"]
    check("D-10 한쪽은 파트 · 다른 쪽은 그 파트가 든 세트 — 원래 세트는 그대로 · 베낀 접촉만 새 세트로(같은 짝이 두 접촉에 들지 않게)", rc == 0 and
          blocks(o, "*SET_PART") == [S5, [S5[0], S5[1], fields(6), S5[3], fields(10)]] and [x[2][:20] for x in blocks(o, "*CONTACT_")] == [fields(1, 5), fields(10, 6)] and
          [(e["how"], e["set"], e["new_set"]) for e in inh] == [("copy", 5, 6)], (blocks(o, "*SET_PART"), contacts_of(rep)))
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
    check("E-15 옛 파트가 든 세트를 옛 파트에 묶는 접촉 — 베낀 접촉 하나가 묶는다(세트는 그대로 — 같은 짝을 두 번 묶지 않는다)", r1[0] == 0 and
          all([c["how"] for c in contacts_of(r[2])["inherited"]] == ["copy"] and blocks(r[3], "*SET_PART") == [S5] and
              [x[2][:20] for x in blocks(r[3], "*CONTACT_")] == [fields(5, 1), fields(5, 10)] for r in (r1, r2)), (contacts_of(r1[2]), contacts_of(r2[2])))
    for tag, a, c, sa, sc in (("E-15b", 1, 5, 3, 2), ("E-15c", 5, 1, 2, 3)):
        rs = [go(b, tag + str(k), Deck_with(S5 + contact("TIED_SURFACE_TO_SURFACE", a, c, sa, sc, cid=3)), near(x=x, y=0.0)) for k, x in enumerate((-1.0, -20.0))]
        cs = [contacts_of(r[2]) for r in rs]
        check(tag + " 어느 쪽이 세트든 닿으면 세트는 그대로 두고 베낀다 · 떨어지면 한 번만 말한다", [(e["how"], e["new_set"], e["gap_mm"]) for e in cs[0]["inherited"]] == [("copy", None, None)] and
              cs[0]["review"] == [] and cs[1]["inherited"] == [] and (whats(rs[1][2]) == ["tied_apart"]) and all(blocks(r[3], "*SET_PART") == [S5] for r in rs), cs)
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
          [(r["what"], r["id"]) for r in c["review"] if r["id"]] == [("tied_segment", 8), ("segment", 9), ("tied_node_set", 11)] and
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
    check("H-3 새 세트를 가리켜야 할 접촉이 인클루드에 — review include_contact · 세트도 짓지 않는다", rc == 0 and same and
          whats(rep) == ["include_contact", "missing_in_card"] and blocks(o, "*SET_PART") == [S5], (out[-300:], contacts_of(rep)))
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


# ── J 닿은 이웃 ──────────────────────────────────────────────────────────────
PAIR = contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
WHOLE = contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0, cid=1)
MOVE_Q = {2: {"action": "transform", "transform": [1, 0, 0, 0, 0, 1, 0, 5.0, 0, 0, 1, 0, 0, 0, 0, 1], "translation": [0, 5.0, 0], "rotation_deg": 0.0}}


def plate(pid, y, nid, eid, x=1.0, h=0.5):
    """xz 평면의 셸 판(3 × 3 절점) — 두께 방향이 y"""
    ns = {nid + i + 3 * j: (x + i * h, y, j * h) for j in range(3) for i in range(3)}
    return ns, [(eid + i + 2 * j, pid, [nid + i + 3 * j, nid + 1 + i + 3 * j, nid + 4 + i + 3 * j, nid + 3 + i + 3 * j]) for j in range(2) for i in range(2)]


def shell_section(sid, t):
    return ["*SECTION_SHELL", fields(sid, 2), fields(*["%g" % t] * 4)]


def with_plate(extra, y, pid=4, secid=5, elem=None, places=((1, 0.0), (2, 1.0), (3, 9.0))):
    """시험 덱 + 옛 셸 파트 pid(xz 판 · x 1 ~ 2). elem 은 요소 줄을 갈음한다(두께 카드 꼴)"""
    ns, es = plate(pid, y, 500, 500)
    d = Deck_with(["*NODE"] + node_lines(ns) + (elem(es) if elem else ["*ELEMENT_SHELL"] + elem_lines(es)) + ["*PART"] + part_lines(pid, secid) + extra, places=places)
    d.pids_all = d.pids + [pid]
    return d


def go4(b, name, d, *new, **kw):
    """셸 옛 파트까지 계획의 파트로 — Deck.lines 는 솔리드 파트만 쓴다"""
    text = d.text()
    added, fs = [], {}
    for row, f in new:
        added.append(row)
        fs.update(f)
    return run_case(b, name, text, make_plan(text.encode(), d.pids_all, added, fs), fs, kw.get("opt", "new_part_contacts: inherit\n"))


def part_j(b):
    print("J 닿은 이웃 — 닿았는데 함께 받는 접촉이 없는 옛 파트마다 한 줄과 경고")
    KIND = "new_part_touch_no_contact"
    at3 = near(x=10.0, y=0.0)   # 셋째 파트(x 9 ~ 10)에만 닿는다
    for tag, opt in (("J-1 inherit", "new_part_contacts: inherit\n"), ("J-2 report", "")):
        rc, out, rep, o = go(b, tag[:3], Deck_with(PAIR), at3, opt=opt)
        w = warned(rep, KIND)
        check(tag + " — 먼 접촉만 물려받고 셋째 파트에 닿으면 말한다", rc == 0 and touches(rep) == [3] and [x["pid"] for x in w] == [10] and "PID 3" in w[0]["detail"] and
              "둘을 함께 받는 접촉이 없다" in why_of(rep, "old_part_touch")[0] and "[WARN] [PID 10] " + KIND in out, (contacts_of(rep), w))
    r1, r2 = go(b, "j3", Deck_with(PAIR), opt=""), go(b, "j3i", Deck_with(PAIR))
    check("J-3 닮은 옛 파트에 닿은 것도 말한다 · 물려받을 접촉이 받는 짝은 report 에서 그렇다고 적고 inherit 에서는 빠진다",
          touches(r1[2]) == [1, 2] and touches(r2[2]) == [1] and len(warned(r1[2], KIND)) == 2 and len(warned(r2[2], KIND)) == 1 and
          ["inherit" in y for y in why_of(r1[2], "old_part_touch")] == [False, True], (contacts_of(r1[2]), contacts_of(r2[2])))
    for tag, extra, want in (("J-4 전체 접촉이 둘을 담는다", WHOLE, []), ("J-5 상자 붙은 전체 접촉은 모른다", contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 5, 0, cid=1, c1=card1(0, 0, 5, 0, 7)), [1, 2]),
                             ("J-6 힘 재는 카드는 접촉이 아니다", contact("FORCE_TRANSDUCER_PENALTY", 0, 0, 5, 0, cid=1), [1, 2]),
                             ("J-7 전체에서 2 만 뺀 접촉", ["*SET_PART_LIST", fields(6), fields(2)] + contact("AUTOMATIC_SINGLE_SURFACE", 6, 0, 6, 0, cid=1), [2]),
                             ("J-8 마모 카드는 접촉이 아니다", ["*CONTACT_ADD_WEAR", fields(1, 1), fields(1)], [1, 2]),
                             ("J-9 이름으로 건 묶음도 접촉이다", contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3), [1])):
        rc, out, rep, o = go(b, tag[:3], Deck_with(extra))
        check(tag, rc == 0 and touches(rep) == want, contacts_of(rep))
        if tag.startswith("J-5"):
            check("J-5b 드는지 모르는 접촉이 있으면 단정하지 않는다", all("드는지 모르는 접촉 1 개" in y for y in why_of(rep, "old_part_touch")), contacts_of(rep))
        if tag.startswith("J-8"):
            check("J-8b 마모 카드는 「드는지 모르는 접촉」 으로 세지 않는다", all("드는지 모르는" not in y for y in why_of(rep, "old_part_touch")) and
                  "하나도 없다" in warned(rep)[0]["detail"], (contacts_of(rep), warned(rep)))
    probe = Deck()
    qn = [n for n in probe.of[2][0] if abs(probe.nodes[n][1] - 1.0) < 1e-9]
    r1, r2 = (go(b, "j10%d" % k, Deck_with(["*SET_NODE_LIST", fields(20), fields(*ids)] + contact("AUTOMATIC_NODES_TO_SURFACE", 20, 0, 4, 5, cid=1)))
              for k, ids in enumerate((qn[:4], [100, 101])))
    check("J-10 상대 쪽 절점 세트가 그 파트의 절점을 담으면 접촉이 있다 · 안 담으면 없다", touches(r1[2]) == [1] and touches(r2[2]) == [1, 2], (contacts_of(r1[2]), contacts_of(r2[2])))
    for tag, gap, want in (("J-11 틈 0.02(5 % 안)", 0.02, [2]), ("J-12 틈 0.03(5 % 밖)", 0.03, [])):
        rc, out, rep, o = go(b, tag[:4], Deck(), far(gap=gap))
        check(tag, rc == 0 and touches(rep) == ([1] if want else []) + want, contacts_of(rep))
    ns, es = cube(3, 13.0, 700, 700)
    rc, out, rep, o = go(b, "j12b", Deck_with(["*NODE"] + node_lines(ns) + ["*ELEMENT_SOLID"] + elem_lines(es)), near(x=11.5, y=0.0))
    check("J-12b 떨어진 두 덩어리로 된 파트의 사이(1.5 · 0.5 떨어짐)는 닿은 것이 아니다", rc == 0 and touches(rep) == [], (out[-300:], contacts_of(rep)))
    r1, r2 = go(b, "j13", Deck(places=((1, -5.0), (2, 1.0), (3, 9.0))), near(), rows=MOVE_Q), go(b, "j13f", Deck(places=((1, -5.0), (2, 1.0), (3, 9.0))), far(gap=5.0), rows=MOVE_Q)
    check("J-13 옮긴 파트는 옮긴 자리로 · 옛 자리는 비었다", touches(r1[2]) == [] and touches(r2[2]) == [2], (contacts_of(r1[2]), contacts_of(r2[2])))
    ns, es = cube(2, 1.0, 2000, 2000, y=5.0)
    data = fragment(2, ns, es)
    rm = {2: {"action": "remesh", "fragment": frag_head("fragment_2.k", data, 2, ns, es)}}
    r1 = go(b, "j14", Deck(places=((1, -5.0), (2, 1.0), (3, 9.0))), near(), rows=rm, files={"fragment_2.k": data})
    r2 = go(b, "j14f", Deck(places=((1, -5.0), (2, 1.0), (3, 9.0))), far(gap=5.0), rows=rm, files={"fragment_2.k": data})
    check("J-14 바꿔 넣은 파트는 새 조각의 겉면으로", touches(r1[2]) == [] and touches(r2[2]) == [2], (contacts_of(r1[2]), contacts_of(r2[2])))
    rc, out, rep, o = go(b, "j15", Deck_with(PAIR), near(x=9.0, y=0.0), rows={3: {"action": "delete"}})
    check("J-15 지우는 파트의 자리에 넣어도 지운 파트는 이웃이 아니다", rc == 0 and touches(rep) == [], (out[-300:], contacts_of(rep)))
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    rc, out, rep, o = go(b, "j16", Deck_with(PAIR), new_part(10, 1, ns, es, deck_pid=None))
    check("J-16 닮은 옛 파트를 몰라도 이웃은 본다", rc == 0 and touches(rep) == [1, 2] and whats(rep) == ["no_basis"], contacts_of(rep))
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    rc, out, rep, o = go(b, "j17", Deck_with(S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3)))
    check("J-17 베낀 접촉이 가리키는 새 세트의 파트도 함께 받는다(옛 파트)", rc == 0 and touches(rep) == [2], contacts_of(rep))
    # 셸 이웃 — 두께의 절반을 뺀 거리
    r1, r2 = (go4(b, "j18%d" % k, with_plate(shell_section(5, t), 3.0), far(gap=0.5)) for k, t in enumerate((1.0, 0.9)))   # 새 파트 y 1.5 ~ 2.5 · 판 y 3
    check("J-18 셸 이웃은 두께 절반을 뺀 거리(t 1 이면 닿고 0.9 면 0.05 떨어졌다)", touches(r1[2]) == [4] and touches(r2[2]) == [], (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))


# ── K 닿음의 뜻 ──────────────────────────────────────────────────────────────
def part_k(b):
    print("K 닿음 — 셸 두께 절반 · 옛 파트의 틈만큼 허용한 것은 거리를 적는다")
    tied = contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    d = Deck_with(tied, places=((1, -0.2), (2, 1.0), (3, 9.0)))
    for opt, key in (("new_part_contacts: inherit\n", "inherited"), ("", "inheritable")):
        r1, r2 = go(b, "k1" + key, d, far(gap=0.2), opt=opt), go(b, "k1n" + key, d, opt=opt)
        g1, g2 = (contacts_of(r[2])[key][0] for r in (r1, r2))
        check("K-1 %s — 옛 파트의 틈(0.2) 덕에 묶은 것은 gap_mm · 닿은 것은 null" % key, g1["gap_mm"] is not None and abs(g1["gap_mm"] - 0.2) < 1e-6 and
              "gap_mm" in g2 and g2["gap_mm"] is None, (g1, g2))
    rc, out, rep, o = go(b, "k2", Deck_with(PAIR), far())
    check("K-2 멀어도 베끼는 보통 접촉은 거리를 적지 않는다(닿음을 묻지 않는다)", contacts_of(rep)["inherited"][0]["gap_mm"] is None, contacts_of(rep))
    # 셸 새 파트 — 판의 중립면이 상대 윗면(y 1)에서 떨어져 있다
    sec = shell_section(5, 2.0) + shell_section(6, 0.1)
    for tag, y, sid, ok in (("K-3 t 2 · 중립면 1.0 위(겉면이 맞닿음)", 2.0, 5, True), ("K-4 t 0.1 · 중립면 0.45 위(겉면 0.4)", 1.45, 6, False)):
        ns, es = plate(10, y, 1000, 1000)
        rc, out, rep, o = go(b, tag[:3], Deck_with(tied + sec), new_part(10, 1, ns, es, secid=sid, shell=True))
        check(tag, rc == 0 and (len(contacts_of(rep)["inherited"]) == 1) is ok and (ok or "0.4 떨어져" in why_of(rep, "tied_apart")[0]), (out[-300:], contacts_of(rep)))
    # 셸 상대 — 파트 · 전체 · 셸 세트 · 세그먼트 세트 · 절점 세트. 판은 y 3(t 1 → 겉면 2.5) · 새 파트 윗면은 2.5 또는 2.4
    seg, nod, shl = ["*SET_SEGMENT", fields(20), fields(500, 501, 504, 503)], ["*SET_NODE_LIST", fields(20), fields(500, 501, 503, 504)], ["*SET_SHELL_LIST", fields(20), fields(500, 501)]
    for tag, extra, c1 in (("K-5 파트", [], card1(1, 4, 3, 3)), ("K-6 전체", [], card1(1, 0, 3, 5)), ("K-7 세그먼트 세트", seg, card1(1, 20, 3, 0)),
                           ("K-8 절점 세트", nod, card1(1, 20, 3, 4)), ("K-9 셸 세트", shl, card1(1, 20, 3, 1))):
        d = with_plate(shell_section(5, 1.0) + extra + contact("TIED_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=3, c1=c1), 3.0, places=((1, -9.0), (2, 20.0), (3, 30.0)))
        d.extra[0:0] = []
        r1 = go4(b, tag[:3], d, far(gap=0.5))
        got = contacts_of(r1[2])
        # 옛 파트(x -9)는 멀어 늘 허용된다 — 거리로 본다(닿았으면 gap_mm 이 null)
        r2 = go4(b, tag[:3] + "f", d, far(gap=0.4))
        far2 = contacts_of(r2[2])
        check(tag + " 상대의 셸 두께 절반을 뺀다", r1[0] == 0 and got["inherited"][0]["gap_mm"] is None and abs(far2["inherited"][0]["gap_mm"] - 0.1) < 1e-6, (r1[1][-300:], got, far2))
    thick = lambda es: ["*ELEMENT_SHELL_THICKNESS"] + [l for e in elem_lines(es) for l in (e, "".join("%16.4f" % v for v in (1.0, 1.0, 0.0, 1.0)))]
    d = with_plate(shell_section(5, 1.0) + contact("TIED_SURFACE_TO_SURFACE", 1, 4, 3, 3, cid=3), 3.0, elem=thick, places=((1, -9.0), (2, 20.0), (3, 30.0)))
    d2 = with_plate(shell_section(5, 0.2) + contact("TIED_SURFACE_TO_SURFACE", 1, 4, 3, 3, cid=3), 3.0, elem=thick, places=((1, -9.0), (2, 20.0), (3, 30.0)))
    r1, r2 = go4(b, "k10", d, far(gap=0.5)), go4(b, "k10b", d2, far(gap=0.5))
    check("K-10 요소마다 실은 두께(THIC)가 먼저다 · 0 인 모서리는 섹션 두께", contacts_of(r1[2])["inherited"][0]["gap_mm"] is None and
          abs((contacts_of(r2[2])["inherited"][0]["gap_mm"] or 0) - 0.1) < 1e-6, (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))
    ns, es = plate(10, 1.45, 1000, 1000)
    rc, out, rep, o = go(b, "k11", Deck_with(tied + ["*SECTION_SHELL", fields(6, 2), fields("0.0")]), new_part(10, 1, ns, es, secid=6, shell=True))
    check("K-11 두께를 모르는 셸은 0 으로 쟀다고 적는다", rc == 0 and "두께를 모르는 셸" in why_of(rep, "tied_apart")[0], contacts_of(rep))
    r1, r2 = (go4(b, "k11%d" % k, with_plate(["*SECTION_SHELL", fields(5, 2), fields(t)] + contact("TIED_SURFACE_TO_SURFACE", 1, 4, 3, 3, cid=3), 1.0, places=((1, 1.0), (2, 20.0), (3, 30.0))),
                  far(gap=0.1)) for k, t in enumerate(("0.0", "0.1")))
    check("K-11b 상대 셸의 두께를 몰라도 적는다 · 알면 적지 않는다", ["두께를 모르는 셸" in why_of(r[2], "tied_apart")[0] for r in (r1, r2)] == [True, False], (contacts_of(r1[2]), contacts_of(r2[2])))
    # 조각이 새 섹션을 가져오면 그 두께
    ns, es = plate(10, 2.0, 1000, 1000)
    row, fs = new_part(10, 1, ns, es, secid=77, shell=True)
    frag = fs["fragment_10.k"].decode().replace("*END", "*SECTION_SHELL_TITLE\nnew\n" + "\n".join((fields(77, 2, "1.0", 2), fields("2.0", "2.0", "2.0", "2.0"))) + "\n*END").encode()
    row["fragment"].update(bytes=len(frag), new_section={"secid": 77, "elform": 2, "nip": 2, "t": 2.0, "why": "새 섹션"})
    fs["fragment_10.k"] = frag
    d = Deck_with(tied)
    text = d.text()
    pl = make_plan(text.encode(), d.pids, [row], fs, maxima=(9999, 9999, 99, 76, 99))
    rc, out, rep, o = run_case(b, "k12", text, pl, fs, "new_part_contacts: inherit\n")
    check("K-12 조각이 가져온 새 섹션의 두께로 잰다", rc == 0 and len(contacts_of(rep)["inherited"]) == 1 and contacts_of(rep)["inherited"][0]["gap_mm"] is None, (out[-600:], contacts_of(rep)))
    # TIEBREAK — 묶음과 같이(사용자 결정 12-22)
    tb = contact("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", 1, 2, 3, 3, cid=4, opt=[fields(2, "10.0", "10.0")])
    r1, r2 = go(b, "k13", Deck_with(WHOLE + tb)), go(b, "k13f", Deck_with(WHOLE + tb), far())
    check("K-13 TIEBREAK 는 전체 접촉이 있어도 닿으면 베끼고 떨어지면 tied_apart", contacts_of(r1[2])["covered_by_all"] is True and
          [e["from"] for e in contacts_of(r1[2])["inherited"]] == [4] and contacts_of(r2[2])["inherited"] == [] and whats(r2[2]) == ["tied_apart"], (contacts_of(r1[2]), contacts_of(r2[2])))
    rc, out, rep, o = go(b, "k14", Deck_with(contact("AUTOMATIC_SINGLE_SURFACE_TIEBREAK", 0, 0, 5, 0, cid=1, opt=[fields(2, "10.0", "10.0")]) + PAIR))
    check("K-14 전체 TIEBREAK 는 새 파트를 막는 전체 접촉이다", rc == 0 and contacts_of(rep)["covered_by_all"] is True and whats(rep) == ["covered_by_all"], contacts_of(rep))
    # 이 계획이 지우는 파트는 처음부터 없는 것처럼 잰다
    S6 = ["*SET_PART_LIST", fields(6), fields(2)]
    del3 = {3: {"action": "delete"}}
    for tag, extra, gone in (("K-15 전체", contact("TIED_SURFACE_TO_SURFACE", 1, 0, 3, 5, cid=3), 7), ("K-16 뺀 파트 세트", S6 + contact("TIED_SURFACE_TO_SURFACE", 1, 6, 3, 6, cid=3), 8)):
        for opt in ("", "new_part_contacts: inherit\n"):
            rc, out, rep, o = go(b, tag[:4] + opt[:3], Deck_with(extra), near(x=9.0, y=0.0), rows=del3, opt=opt)
            c = contacts_of(rep)
            check("%s 를 상대로 묶을 때 지우는 파트의 옛 겉면에 닿은 것은 닿은 것이 아니다(%s)" % (tag, opt.strip()[-7:] or "report"), rc == 0 and
                  c["inherited"] == c["inheritable"] == [] and "에서 %d 떨어져" % gone in why_of(rep, "tied_apart")[0], (out[-300:], c))
    rc, out, rep, o = go(b, "k17", Deck_with(S6 + contact("TIED_SURFACE_TO_SURFACE", 1, 6, 3, 6, cid=3), places=((1, 0.0), (2, 1.0), (3, 0.0 - 1.0))), far())
    check("K-17 뺀 파트 세트를 상대로 묶을 때 뺀 파트에 가까운 것은 닿은 것이 아니다", rc == 0 and contacts_of(rep)["inherited"] == [], contacts_of(rep))
    rc, out, rep, o = go(b, "k17b", Deck_with(S6 + contact("TIED_SURFACE_TO_SURFACE", 1, 6, 3, 6, cid=3), places=((1, -3.0), (2, 1.0), (3, -4.0))))
    check("K-17b — 뺀 파트에만 닿았다", rc == 0 and contacts_of(rep)["inherited"] == [] and whats(rep)[0] == "tied_apart", contacts_of(rep))
    # 단일면 묶음 — 상대는 같은 세트의 다른 파트
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 2)]
    one = contact("AUTOMATIC_SINGLE_SURFACE_TIED", 5, 0, 2, 0, cid=3)
    r1, r2 = go(b, "k18", Deck_with(S5 + one)), go(b, "k18f", Deck_with(S5 + one), far())
    check("K-18 단일면 묶음 — 같은 세트의 파트에 닿을 때만 든다", blocks(r1[3], "*SET_PART") == [S5 + [fields(10)]] and blocks(r2[3], "*SET_PART") == [S5] and
          whats(r2[2]) == ["tied_apart"], (contacts_of(r1[2]), contacts_of(r2[2])))
    rc, out, rep, o = go(b, "k19", Deck_with(contact("TIED_SURFACE_TO_SURFACE", 1, 1, 3, 3, cid=3)), far())
    check("K-19 자신과 묶이던 접촉은 닿음을 묻지 않고 새 파트가 자신과 묶인다", rc == 0 and [x[2][:20] for x in blocks(o, "*CONTACT_")] == [fields(1, 1), fields(10, 10)], contacts_of(rep))
    # 반올림 여유 — 1e6 자리의 틈 0.025(= 5 %)는 덱 글자로 되읽으면 그보다 크다
    X = 1.0e6
    d = Deck_with(tied)
    d.nodes = {k: (p[0], p[1] + X, p[2]) for k, p in d.nodes.items()}
    ns, es = cube(10, 1.0, 1000, 1000, y=X + 1.0252)
    gap = min(float("%.9e" % p[1]) for p in ns.values()) - max(float("%.9e" % p[1]) for p in d.nodes.values())
    rc, out, rep, o = go(b, "k20", d, new_part(10, 1, ns, es))
    check("K-20 먼 자리의 반올림만큼은 닿음으로 본다(틈 %.4f > 0.025)" % gap, gap > 0.025 and rc == 0 and len(contacts_of(rep)["inherited"]) == 1 and
          contacts_of(rep)["inherited"][0]["gap_mm"] is None, contacts_of(rep))
    d.extra = []
    rc, out, rep, o = go(b, "k21", d, new_part(10, 1, ns, es))
    check("K-21 닿은 이웃도 같은 여유로 본다", rc == 0 and touches(rep) == [1, 2], contacts_of(rep))


# ── L 접촉 밖의 카드 ─────────────────────────────────────────────────────────
def part_l(b):
    print("L 옛 파트를 담은 다른 카드 가운데 새 파트가 빠진 것")
    probe = Deck()
    bn, qn = probe.of[1][0], probe.of[2][0]
    # 5 · 30 은 옛 파트(1)의 세트 · 6 · 31 은 다른 파트(2)의 세트 · 7 · 32 는 새 파트까지 담는 범위
    SETS = ["*SET_PART_LIST", fields(5), fields(1), "*SET_PART_LIST", fields(6), fields(2), "*SET_PART_LIST_GENERATE", fields(7), fields(1, 99),
            "*SET_NODE_LIST", fields(30), fields(*bn[:4]), "*SET_NODE_LIST", fields(31), fields(*qn[9:13]), "*SET_NODE_LIST_GENERATE", fields(32), fields(1, 9999)]
    v, z = fields("1.0", "0.0", "0.0"), fields("0.0")
    P, S, N = (1, 2, None), (5, 6, 7), (30, 31, 32)
    # (이름, 번호 셋(옛 · 남 · 모두), 카드 묶음을 짓는 함수) — 묶음 둘을 이어 둘째 자리도 읽는지 본다
    table = [
        ("*INITIAL_VELOCITY", N, lambda i: [fields(i), v]),
        ("*INITIAL_VELOCITY", N, lambda i: [fields(i, 31), v, z]),
        ("*INITIAL_VELOCITY_GENERATION", S, lambda i: [fields(i, 1, 0, 1), z]),
        ("*INITIAL_VELOCITY_GENERATION", P, lambda i: [fields(i, 2, 0, 1), z]),
        ("*INITIAL_VELOCITY_GENERATION", N, lambda i: [fields(i, 3, 0, 1), z]),
        ("*INITIAL_VELOCITY_NODE", (bn[0], qn[9], None), lambda i: [fields(i, "1.0")]),
        ("*INITIAL_VELOCITY_RIGID_BODY", P, lambda i: [fields(i, "1.0")]),
        ("*INITIAL_TEMPERATURE_SET", N, lambda i: [fields(i, "20.0")]),
        ("*BOUNDARY_TEMPERATURE_SET", N, lambda i: [fields(i, 0, "20.0")]),
        ("*BOUNDARY_SPC_SET", N, lambda i: [fields(i, 0, 1, 1, 1)]),
        ("*BOUNDARY_SPC_SET_ID", N, lambda i: [fields(5, "x"), fields(i, 0, 1, 1, 1)]),
        ("*BOUNDARY_SPC_SET_BIRTH_DEATH", N, lambda i: [fields(i, 0, 1, 1, 1), fields("0.0", "1.0")]),
        ("*BOUNDARY_PRESCRIBED_MOTION_SET", N, lambda i: [fields(i, 1, 2, 9)]),
        ("*BOUNDARY_PRESCRIBED_MOTION_SET_ID", N, lambda i: [fields(5, "x"), fields(i, 9, 2, 9), fields("0.0", "0.0")]),
        ("*BOUNDARY_PRESCRIBED_MOTION_RIGID", P, lambda i: [fields(i, 1, 4, 9), fields("0.0", "0.0")]),
        ("*BOUNDARY_SPC_SYMMETRY_PLANE", P, lambda i: [fields(5, i), fields("0.1")]),
        ("*BOUNDARY_SPC_SYMMETRY_PLANE_SET", S, lambda i: [fields(5, i), fields("0.1")]),
        ("*RIGIDWALL_PLANAR", N, lambda i: [fields(i), z]),
        ("*RIGIDWALL_PLANAR_ID", N, lambda i: [fields(5), fields(i), z]),
        ("*RIGIDWALL_PLANAR_FINITE_MOVING_FORCES_ORTHO", N, lambda i: [fields(i)] + [fields(5)] * 6),
        ("*RIGIDWALL_GEOMETRIC_FLAT", N, lambda i: [fields(i), z, z]),
        ("*RIGIDWALL_GEOMETRIC_SPHERE_MOTION_ID", N, lambda i: [fields(5), fields(i), z, z, z]),
        ("*LOAD_BODY_PARTS", S, lambda i: [fields(i)]),
        ("*LOAD_BODY_GENERALIZED_SET_PART", S, lambda i: [fields(i, 5), z]),
        ("*LOAD_BODY_GENERALIZED_SET_NODE", N, lambda i: [fields(i, 5), z]),
        ("*LOAD_GRAVITY_PART", P, lambda i: [fields(i, 3, 9)]),
        ("*LOAD_GRAVITY_PART_SET", S, lambda i: [fields(i, 3, 9)]),
        ("*LOAD_NODE_SET", N, lambda i: [fields(i, 1, 9)]),
        ("*LOAD_NODE_SET_ONCE", N, lambda i: [fields(i, 1, 9), fields(5)]),
        ("*LOAD_RIGID_BODY", P, lambda i: [fields(i, 1, 9)]),
        ("*LOAD_THERMAL_CONSTANT", N, lambda i: [fields(i), z]),
        ("*DAMPING_PART_MASS", P, lambda i: [fields(i, 9, "1.0", 1), z]),
        ("*DAMPING_PART_MASS_SET", S, lambda i: [fields(i, 9)]),
        ("*DAMPING_PART_STIFFNESS", P, lambda i: [fields(i, "0.1")]),
        ("*DAMPING_PART_STIFFNESS_SET", S, lambda i: [fields(i, "0.1")]),
        ("*DAMPING_PART_STRUCTURAL", P, lambda i: [fields(i, "0.1")]),
        ("*DAMPING_FREQUENCY_RANGE", S, lambda i: [fields("0.1", 1, 5, i)]),
        ("*DAMPING_FREQUENCY_RANGE_DEFORM", S, lambda i: [fields("0.1", 1, 5, i, 0, 0, 0, 1), fields(0, 0, 0, 5)]),   # ICARD2 는 여덟째 칸(Vol_I)
        ("*DAMPING_RELATIVE", S, lambda i: [fields("0.1", 1, 2, i)]),
        ("*DEFORMABLE_TO_RIGID", P, lambda i: [fields(i, 0, "PART")]),
        ("*DEFORMABLE_TO_RIGID", S, lambda i: [fields(i, 0, "PSET")]),
        ("*ELEMENT_MASS_PART", P, lambda i: ["%8d%16.4f" % (i, 1.0)]),
        ("*ELEMENT_MASS_PART_SET", S, lambda i: ["%8d%16.4f" % (i, 1.0)]),
    ]
    for k, (kw, (old, other, every), card) in enumerate(table):
        got = {}
        for tag, i in (("old", old), ("other", other), ("every", every)):
            if i is None:
                continue
            d = Deck_with(SETS + [kw] + card(other) + card(i))
            rc, out, rep, o = go(b, "l%d%s" % (k, tag), d, opt="")
            rv = [(r["what"], r["keyword"], r["line"]) for r in contacts_of(rep).get("review", []) if r["what"] in ("missing_in_card", "card_unread")]
            got[tag] = (rc, rv, d.lines().index(kw) + 1, len(warned(rep, "new_part_no_initial_velocity")))
        rc, rv, line, vel = got["old"]
        ok = rc == 0 and rv == [("missing_in_card", kw, line)] and vel == (1 if kw.startswith("*INITIAL_VELOCITY") else 0)
        ok = ok and all(got[t][0] == 0 and got[t][1] == [] and got[t][3] == 0 for t in ("other", "every") if t in got)
        check("L-1 %s(%s) — 옛 파트의 것이면 한 줄 · 남의 것 · 새 파트까지 담는 것이면 없다" % (kw, {5: "파트 세트", 30: "절점 세트", 1: "PID"}.get(old, "절점")), ok, got)
    # 0 = 모두 · 상자 · 빼는 세트
    vel = lambda *c: ["*INITIAL_VELOCITY"] + [x for i in c for x in (fields(*i), v) + ((z,) if len(i) > 1 and i[1] else ())]
    for tag, extra, want, warn in (("L-2 NSID 0(모든 절점)", vel((0,)), [], 0), ("L-3 NSID 0 · 옛 파트를 빼는 세트", vel((0, 30)), ["missing_in_card"], 0),
                                   ("L-4 NSID 0 · 상자", vel((0, 0, 7)), ["card_unread"], 0), ("L-5 한 카드는 모두 · 한 카드는 옛 파트만", vel((0,), (30,)), ["missing_in_card"], 0),
                                   ("L-5b 새 파트를 빼는 세트만 있다", ["*SET_NODE_LIST_GENERATE", fields(33), fields(1000, 9999)] + vel((30, 33)), ["missing_in_card"], 1),
                                   ("L-6 매개변수 번호", vel(("&ns",)), ["card_unread"], 0), ("L-7 댐핑 PSID 0(모든 파트)", ["*DAMPING_FREQUENCY_RANGE", fields("0.1", 1, 5)], [], 0)):
        rc, out, rep, o = go(b, tag[:3], Deck_with(SETS + extra))
        check(tag, rc == 0 and whats(rep) == want and len(warned(rep, "new_part_no_initial_velocity")) == warn, (contacts_of(rep), rep.get("warnings")))
    rc, out, rep, o = go(b, "l8", Deck_with(SETS + ["*INITIAL_VELOCITY_GENERATION", fields(5, 1, 0, "1.0"), z]))
    w = warned(rep, "new_part_no_initial_velocity")
    check("L-8 inherit 에서도 초기 속도가 빠지면 따로 경고한다 · 카드 이름을 적는다 · 덱의 카드는 그대로", rc == 0 and [x["pid"] for x in w] == [10] and
          "*INITIAL_VELOCITY_GENERATION" in w[0]["detail"] and len(blocks(o, "*INITIAL_VELOCITY")) == 1 and "[WARN] [PID 10] new_part_no_initial_velocity" in out, (w, out[-300:]))
    inert = lambda vx: ["*PART_INERTIA", "part 5", fields(5, 1, 1), fields("0.0", "0.0", "0.0", "1.0"), fields("1.0"), fields(vx)]
    r1, r2 = (go(b, "l9%d" % k, Deck_with(inert(vx)), near(like=5)) for k, vx in enumerate(("3.0", "0.0")))
    check("L-9 *PART_INERTIA 의 초기 속도도 본다 · 0 이면 없다", [r["keyword"] for r in contacts_of(r1[2])["review"] if r["what"] == "missing_in_card"] == ["*PART_INERTIA"] and
          len(warned(r1[2], "new_part_no_initial_velocity")) == 1 and "missing_in_card" not in whats(r2[2]) and not warned(r2[2], "new_part_no_initial_velocity"),
          (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))
    for tag, extra, want in (("L-10 칸 뜻을 모르는 카드에 그 세트 번호가 있다", ["*DEFINE_FRICTION_SCALING", fields(1, 5)], ["card_unread"]),
                             ("L-11 새 파트도 든 세트 번호면 말하지 않는다", ["*DEFINE_FRICTION_SCALING", fields(1, 7)], []),
                             ("L-12 출력 · 세트의 세트는 말하지 않는다", ["*DATABASE_CROSS_SECTION_SET", fields(9, 0, 5), "*SET_PART_ADD", fields(8), fields(5), "*INTERFACE_SPRINGBACK_LSDYNA", fields(5)], []),
                             ("L-13 제어 카드의 파트 세트 칸", ["*CONTROL_ACCURACY", fields(0, 0, 5)], ["missing_in_card"]),
                             ("L-14 대칭면 카드의 둘째 줄은 번호가 아니다", ["*BOUNDARY_SPC_SYMMETRY_PLANE_SET", fields(1, 6), fields(9, 5)], [])):
        rc, out, rep, o = go(b, tag[:4], Deck_with(SETS + extra))
        check(tag, rc == 0 and whats(rep) == want, contacts_of(rep))
    rc, out, rep, o, d, same = include_case(b, "l15", [], SETS[:3] + ["*DAMPING_PART_MASS_SET", fields(5, 9)])
    m = [r for r in contacts_of(rep)["review"] if r["what"] == "missing_in_card"]
    check("L-15 인클루드의 카드도 본다 — 파일과 그 안의 줄", rc == 0 and [(r["file"], r["line"]) for r in m] == [("inc/c.k", 5)], (out[-300:], contacts_of(rep)))
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    rc, out, rep, o = go(b, "l16", Deck_with(SETS + ["*DAMPING_PART_MASS_SET", fields(5, 9)]), new_part(10, 1, ns, es, deck_pid=None))
    check("L-16 닮은 옛 파트를 모르면 견줄 것이 없다", rc == 0 and whats(rep) == ["no_basis"], contacts_of(rep))


# ── M 검토가 찾은 결함(12-22) ────────────────────────────────────────────────
def part_m(b):
    print("M 읽지 못한 접촉 · 상자 · 드문 번호 · 이중 짝")
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    pair5 = contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3)
    wide = lambda *v: "".join("%20s" % x for x in v)
    plus = ["*CONTACT_TIED_SURFACE_TO_SURFACE +", wide(5, 2, 2, 3), C2, C3]
    amp = lambda a: contact("TIED_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=4, c1=a)
    for tag, extra, how in (("M-1 Card 1 에 매개변수", amp(card1(5, 2, 2, 3, "&box1")), "set_copy"), ("M-2 세트 번호가 매개변수", amp(card1("&s", 2, 2, 3)), "set_copy"),
                            ("M-3 20 칸 접촉", plus, "set_copy"), ("M-4 20 칸 접촉이 다른 세트를 쓴다", ["*CONTACT_TIED_SURFACE_TO_SURFACE +", wide(77, 2, 2, 3), C2, C3], "set_add"),
                            ("M-5 대칭면 구속(_SET)", ["*BOUNDARY_SPC_SYMMETRY_PLANE_SET", fields(1, 5), fields("0.1")], "set_copy"),
                            ("M-6 대칭면 구속(파트 번호 5)", ["*BOUNDARY_SPC_SYMMETRY_PLANE", fields(1, 5), fields("0.1")], "set_add"),
                            ("M-7 다른 카드의 세트 번호가 매개변수", ["*DAMPING_PART_MASS_SET", fields("&s", 9)], "set_copy"),
                            ("M-8 IGS -5", ["*CONTROL_IMPLICIT_GENERAL", fields(1, "0.1", 0, 0, -5)], "set_copy"), ("M-9 IGS 5", ["*CONTROL_IMPLICIT_GENERAL", fields(1, "0.1", 0, 0, 5)], "set_add"),
                            ("M-10 IRIGID 5", ["*INITIAL_VELOCITY", fields(0, 0, 0, 5), fields("1.0")], "set_copy"),
                            ("M-11 PIDOSU 5", ["*CONTROL_ACCURACY", fields(0, 0, 5)], "set_copy"), ("M-12 PSFAIL 5", ["*CONTROL_SOLID", fields(0, 0, 0, 0, 5)], "set_copy")):
        rc, out, rep, o = go(b, tag[:4], Deck_with(S5 + pair5 + extra))
        inh = contacts_of(rep)["inherited"]
        want = [S5 + [fields(10)]] if how == "set_add" else [S5, [S5[0], fields(6), S5[2], fields(10)]]
        check(tag + " — " + how, rc == 0 and [e["how"] for e in inh] == [how] and blocks(o, "*SET_PART") == want, (out[-300:], inh, blocks(o, "*SET_PART")))
    # 고칠 수 없는 세트
    for tag, extra in (("M-13 정의가 둘인 세트", S5 + ["*SET_PART_LIST", fields(5), fields(3)]), ("M-14 20 칸 세트", ["*SET_PART_LIST +", wide(5), wide(1, 3)])):
        rc, out, rep, o = go(b, tag[:4], Deck_with(extra + pair5))
        check(tag + " — 짓지 않고 review", rc == 0 and contacts_of(rep)["inherited"] == [] and whats(rep) == ["part_set"] and
              blocks(o, "*SET_PART") == blocks(extra + ["*END"], "*SET_PART"), (out[-300:], contacts_of(rep)))
    left = lambda *v: "".join("%-20s" % x for x in v)
    rc, out, rep, o = go(b, "m14b", Deck_with(["*SET_PART_LIST_TITLE +", "set five", left(5), left(1, 3)] + pair5))
    check("M-14b 왼쪽에 붙여 쓴 20 칸 세트 — 10 칸으로도 읽히지만 고치지 않는다", rc == 0 and contacts_of(rep)["inherited"] == [] and "20 칸" in why_of(rep, "part_set")[0], contacts_of(rep))
    rc, out, rep, o = go(b, "m14c", Deck_with(["*SET_PART_LIST_COLLECT", fields(5), fields(1), "*SET_PART_LIST_COLLECT", fields(5), fields(3)] + pair5))
    check("M-14c 나눠 적은 세트(_COLLECT 둘)는 고치지 않는다", rc == 0 and contacts_of(rep)["inherited"] == [] and "정의가 2 개" in why_of(rep, "part_set")[0], contacts_of(rep))
    rc, out, rep, o = go(b, "m15", Deck_with(["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE +", wide(1, 2, 3, 3), C2, C3]))
    check("M-15 20 칸 접촉은 베끼지 않는다", rc == 0 and contacts_of(rep)["inherited"] == [] and whats(rep) == ["contact_unread"], contacts_of(rep))
    many = [near(20 + k, 1, 1.0 + 3 * k, 1.0, 1000 * (k + 1)) for k in range(9)]
    rc, out, rep, o = go(b, "m16", Deck_with(S5 + pair5), *many)
    check("M-16 새 파트 아홉 — 목록은 한 줄에 여덟", rc == 0 and blocks(o, "*SET_PART") == [S5 + [fields(*range(20, 28)), fields(28)]], (out[-300:], blocks(o, "*SET_PART")))
    G = ["*SET_PART_LIST_GENERATE", fields(5), fields(1, 1)]
    rc, out, rep, o = go(b, "m17", Deck_with(G + pair5), *many[:5])
    check("M-17 새 파트 다섯 — 범위는 한 줄에 짝 넷", rc == 0 and blocks(o, "*SET_PART") == [G + [fields(20, 20, 21, 21, 22, 22, 23, 23), fields(24, 24)]], (out[-300:], blocks(o, "*SET_PART")))
    # 읽지 못한 접촉이 있으면 단정하지 않는다
    rc, out, rep, o = go(b, "m18", Deck_with(contact("AUTOMATIC_SINGLE_SURFACE", 0, 0, 0, 0, cid=1, c1=card1(0, 0, 5, 0, 0, 0, "&prt", 1))), opt="")
    w = warned(rep)
    check("M-18 읽지 못한 전체 접촉 — 「하나도 없다」 고 하지 않고 모르는 접촉 수를 적는다", rc == 0 and len(w) == 1 and "하나도 없다" not in w[0]["detail"] and
          "읽은 접촉 가운데는 없다" in w[0]["detail"] and "모르는 접촉 1 개" in w[0]["detail"], w)
    # 옛 파트 쪽 상자
    for tag, extra, c1, key in (("M-19 파트 쪽", [], card1(1, 2, 3, 3, 4), "copy"), ("M-20 파트 세트 쪽", S5, card1(5, 2, 2, 3, 4), "set_add"), ("M-21 상대로 든 쪽", [], card1(2, 1, 3, 3, 0, 4), "copy")):
        rc, out, rep, o = go(b, tag[:4], Deck_with(extra + contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=3, c1=c1)))
        w = warned(rep)
        check(tag + " 상자 — 베끼되 contact_box 로 말하고 경고를 끄지 않는다", rc == 0 and [e["how"] for e in contacts_of(rep)["inherited"]] == [key] and
              whats(rep) == ["contact_box"] and len(w) == 1 and "상자" in w[0]["detail"] and touches(rep) == [1, 2], (contacts_of(rep), w))
    rc, out, rep, o = go(b, "m22", Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 0, 0, 0, 0, cid=3, c1=card1(1, 2, 3, 3, 0, 4))))
    check("M-22 상대 쪽 상자는 새 파트가 드는 것과 무관하다 · 이웃은 모른다고 말한다", rc == 0 and whats(rep) == [] and not warned(rep) and touches(rep) == [1, 2], contacts_of(rep))
    # CID
    own = contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 2, 3, 3, cid=40)
    pcid = ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "%10s%s" % ("&cid1", "title"), card1(1, 2, 3, 3), C2, C3]
    for tag, par, want, rv in (("M-23 CID 매개변수(값 77)", ["*PARAMETER", "I   cid1  %10d" % 77], 78, []), ("M-24 쉼표로 쓴 매개변수", ["*PARAMETER", "I cid1, 77"], 78, []),
                               ("M-25 식으로 준 값(모른다)", ["*PARAMETER_EXPRESSION", "I   cid1  other + 1"], 41, ["contact_id"])):
        rc, out, rep, o = go(b, tag[:4], Deck_with(par + own + pcid))
        check(tag, rc == 0 and contacts_of(rep)["inherited"][0]["to"] == want and whats(rep) == rv, (out[-300:], contacts_of(rep)))
    no_id = contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 2, 3, 3)
    rc, out, rep, o = go(b, "m26", Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=1) + no_id))
    check("M-26 CID 없는 접촉이 섞이면 새 CID 는 접촉 수 위 — 차례 번호 1 · 2 · 3 과 겹치지 않는다", rc == 0 and contacts_of(rep)["inherited"][0]["to"] > 3 and whats(rep) == [], contacts_of(rep))
    r1, r2 = (go(b, "m27%d" % k, Deck_with(contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3) + contact("AUTOMATIC_SURFACE_TO_SURFACE", 3, 2, 3, 3, cid=c))) for k, c in enumerate((3, 9)))
    check("M-27 베낀 접촉에도 CID 가 없으면 차례 번호(3)가 덱의 CID 와 겹칠 때 말한다", whats(r1[2]) == ["contact_id"] and whats(r2[2]) == [], (contacts_of(r1[2]), contacts_of(r2[2])))
    # 인클루드의 *PARAMETER_LOCAL
    local = ["*PARAMETER_LOCAL", "R   myfs         0.3"]
    use = ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID", "%10dabc" % 60, card1(1, 2, 3, 3), fields("&myfs", "0.1"), C3]
    for tag, inc, ok in (("M-28 그 이름을 쓰는 접촉", local + use, False), ("M-29 안 쓰는 접촉", local + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=60), True),
                         ("M-30 보통 *PARAMETER 를 쓰는 접촉", ["*PARAMETER"] + local[1:] + use, True)):
        rc, out, rep, o, d, same = include_case(b, tag[:4], [], inc)
        check(tag + (" 은 주 덱에 베낀다" if ok else " 은 베끼지 않는다(그 파일을 다 읽으면 값이 사라진다)"), rc == 0 and same and len(contacts_of(rep)["inherited"]) == ok and
              whats(rep) == ([] if ok else ["include_contact"]) and not (not ok and any("&myfs" in l for l in o)), (out[-300:], contacts_of(rep)))
    rc, out, rep, o, d, same = include_case(b, "m31", contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3), local + ["*SET_PART_LIST", fields(5, "&myfs"), fields(1, 3)])
    check("M-31 세트가 그 이름을 쓰면 세트도 베끼지 않는다", rc == 0 and same and contacts_of(rep)["inherited"] == [] and whats(rep) == ["part_set"], (out[-300:], contacts_of(rep)))
    # 파트마다 준 마찰
    fr = lambda fs, fd="0.0": contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)[:-2] + [fields(fs, fd), C3]
    table = lambda i, *rows: ["*DEFINE_FRICTION", fields(i, "0.1")] + [fields(*r) for r in rows]
    PS = ["*SET_PART_LIST", fields(8), fields(1), "*SET_PART_LIST_GENERATE", fields(9), fields(1, 99)]
    row = (1, 2, "0.3", "0.3")
    for tag, extra, n in (("M-32 표에 옛 파트의 짝", table(7, row) + fr("-2.0"), 1), ("M-33 표에 새 파트의 짝도", table(7, row, (2, 10)) + fr("-2.0"), 0),
                          ("M-34 표가 둘이면 FD 의 표만", table(7, (3, 2)) + table(8, row) + fr("-2.0", "7.0"), 0), ("M-35 FD 의 표에 있다", table(7, row) + table(8, (3, 2)) + fr("-2.0", "7.0"), 1),
                          ("M-36 파트 세트로 준 짝(PSET)", PS + table(7, (8, 2, "0.3", 0, 0, 0, "PSET")) + fr("-2.0"), 1),
                          ("M-37 새 파트도 든 파트 세트", PS + table(7, (9, 2, "0.3", 0, 0, 0, "PSET")) + fr("-2.0"), 0), ("M-38 FS 가 보통 값이면 보지 않는다", table(7, row) + fr("0.2"), 0)):
        rc, out, rep, o = go(b, tag[:4], Deck_with(extra))
        check(tag, rc == 0 and whats(rep) == ["part_friction"] * n, contacts_of(rep))
    d = Deck_with(["*PART_CONTACT", "part 5", fields(5, 1, 1), fields("0.4", "0.4")] + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 3, 3, cid=3)[:-2] + [fields("-1.0"), C3])
    rc, out, rep, o = go(b, "m39", d, near(like=5))
    check("M-39 FS -1 — 옛 파트의 *PART_CONTACT 마찰은 새 파트에 없다", rc == 0 and whats(rep) == ["part_friction"], (out[-300:], contacts_of(rep)))
    # 이중 짝 — 새 파트 둘
    n1, n2 = near(10, 1, 1.0, 1.0, 1000), near(11, 1, 2.0, 1.0, 2000)
    rc, out, rep, o = go(b, "m40", Deck_with(S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3)), n1, n2)
    cs, st = [x[2][:20] for x in blocks(o, "*CONTACT_")], {x[1]: x[2:] for x in blocks(o, "*SET_PART")}
    members = lambda sid: {int(v) for l in st[sid] for v in l.split()}
    pairs = []
    for c in cs:
        a, s = int(c[:10]), c[10:20]
        pairs += [frozenset((a, m)) for m in members(s)]
    want = {frozenset(p) for p in ((1, 1), (1, 3), (10, 1), (10, 3), (10, 10), (11, 1), (11, 3), (11, 10), (11, 11))}
    check("M-40 한쪽 파트 · 다른 쪽 그 파트가 든 세트 · 새 파트 둘 — 필요한 짝이 저마다 한 번", rc == 0 and len(pairs) == len(set(pairs)) and set(pairs) == want and
          whats(rep, 0) == whats(rep, 1) == [], (cs, st, contacts_of(rep), contacts_of(rep, 1)))
    G2 = S5 + ["*SET_PART_LIST", fields(5), fields(9)]
    rc, out, rep, o = go(b, "m41", Deck_with(G2 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3)))
    check("M-41 그 세트를 베낄 수 없으면 원래 세트를 가리킨 채 베끼고 말한다", rc == 0 and [x[2][:20] for x in blocks(o, "*CONTACT_")] == [fields(1, 5), fields(10, 5)] and
          "part_set" in whats(rep), contacts_of(rep))


# ── N 새 파트 둘 사이 ────────────────────────────────────────────────────────
def part_n(b):
    print("N 새 파트 둘 사이의 접촉")
    n1 = near(10, 1, 1.0, 1.0, 1000)
    rc, out, rep, o = go(b, "n1", Deck(), n1, near(11, 1, 2.2, 1.0, 2000))
    check("N-1 새 파트 둘 사이 0.2(모서리의 40 %)는 닿은 것이 아니다", rc == 0 and whats(rep, 0) == whats(rep, 1) == [], contacts_of(rep))
    S5 = ["*SET_PART_LIST", fields(5), fields(2, 3)]
    d = Deck_with(S5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3))
    for tag, a, c in (("N-2", 1, 2), ("N-3", 2, 1)):
        rc, out, rep, o = go(b, tag, d, near(10, a, 1.0, 1.0, 1000), near(11, c, 2.0, 1.0, 2000))
        check("%s 베낀 접촉이 두 새 파트를 함께 받으면 말하지 않는다(닮은 파트 %d · %d)" % (tag, a, c), rc == 0 and "new_parts_touch" not in whats(rep, 0) + whats(rep, 1), (contacts_of(rep), contacts_of(rep, 1)))
    rc, out, rep, o = go(b, "n4", Deck_with(PAIR), near(10, 1, 1.0, 1.0, 1000), near(11, 2, 2.0, 1.0, 2000))
    check("N-4 저마다 베낀 접촉은 두 새 파트를 함께 받지 않는다", rc == 0 and "new_parts_touch" in whats(rep, 0) and "new_parts_touch" in whats(rep, 1), contacts_of(rep))
    # 옛 묶음 짝(1 - 2)의 닮은꼴 둘 — 전체 접촉이 둘을 막아도 붙이지는 않는다
    tied = contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=4)
    two = lambda a, c: (near(10, a, 20.0, 0.0, 1000), near(11, c, 21.0, 0.0, 2000))
    r1, r2, r3 = go(b, "n5", Deck_with(WHOLE + tied), *two(1, 2)), go(b, "n5b", Deck_with(WHOLE + tied), *two(1, 3)), go(b, "n5c", Deck_with(WHOLE + tied), *two(1, 1))
    y = why_of(r1[2], "new_parts_touch")
    check("N-5 옛 묶음 짝의 닮은꼴 둘이 닿으면 전체 접촉이 있어도 말한다 · 묶이지 않던 짝이면 말하지 않는다", whats(r1[2]) == whats(r1[2], 1) == ["tied_apart", "new_parts_touch"] and
          "붙이던" in y[0] and [r["other"] for r in contacts_of(r1[2])["review"] if r["what"] == "new_parts_touch"] == [11] and
          "new_parts_touch" not in whats(r2[2]) + whats(r3[2]), (contacts_of(r1[2]), contacts_of(r2[2])))
    S6 = ["*SET_PART_LIST", fields(6), fields(1, 2)]
    rc, out, rep, o = go(b, "n6", Deck_with(WHOLE + S6 + contact("TIED_SURFACE_TO_SURFACE", 6, 6, 2, 2, cid=4)), near(10, 1, 1.0, 1.0, 1000), near(11, 2, 2.0, 1.0, 2000))
    check("N-6 물려받은 묶음이 두 새 파트를 붙이면 말하지 않는다", rc == 0 and whats(rep, 0) == whats(rep, 1) == [], (contacts_of(rep), contacts_of(rep, 1)))
    # 점용접 재질
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    for tag, mat in (("N-7 *MAT_SPOTWELD", "*MAT_SPOTWELD"), ("N-8 *MAT_100", "*MAT_100")):
        d = Deck_with(["*SET_PART_LIST", fields(6), fields(3)] + contact("AUTOMATIC_SINGLE_SURFACE", 6, 0, 6, 0, cid=1) + [mat, fields(9, "7.8e-9", "2.1e5", "0.3")])
        rc, out, rep, o = go(b, tag[:3], d, new_part(10, 1, ns, es, mid=9))
        check(tag + " 새 파트는 뺀 파트 세트로 건 전체 접촉에도 들지 않는다", rc == 0 and contacts_of(rep)["covered_by_all"] is False and len(warned(rep)) == 1, (out[-300:], contacts_of(rep)))


# ── O 되읽기 ─────────────────────────────────────────────────────────────────
def part_o(b):
    """쓴 덱의 접촉이 기대와 다르면 verify 로 거절한다 — gdb 로 되읽기 앞에 멈춰 임시 산출을 바꾼다(못 멈추면 SKIP)"""
    print("O 쓴 덱의 되읽기")
    gdb = shutil.which("gdb")
    d = Deck_with(["*SET_PART_LIST", fields(5), fields(1, 3)] + contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3) + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=4))
    for tag, old, new, why in (("O-1 베낀 접촉의 상대", fields(10, 2, 3, 3), fields(10, 3, 3, 3), "접촉"), ("O-2 세트에 더한 줄", "\n" + fields(10) + "\n", "\n" + fields(11) + "\n", "파트 세트"),
                               ("O-0 바꾸지 않으면 지난다", "", "", "")):
        go(b, "o_" + tag[:3], d)
        dd = os.path.join(TMP, "o_" + tag[:3])
        for n in ("out.k", "out_carryover.json"):
            os.remove(os.path.join(dd, n))
        with open(os.path.join(dd, "swap.py"), "w") as f:
            f.write("import glob, sys\nold, new = %r, %r\nfor p in glob.glob('.*.k') + glob.glob('*.k'):\n    s = open(p, 'rb').read().decode('utf-8', 'surrogateescape')\n"
                    "    if s.count('=== apply_carryover_plan') and s.count(old) and old:\n        open(p, 'wb').write(s.replace(old, new, 1).encode('utf-8', 'surrogateescape'))\n        print('SWAPPED')\n" % (old, new))
        out = ""
        if gdb:
            p = subprocess.run([gdb, "-batch", "-nx", "-ex", "set pagination off", "-ex", "set breakpoint pending on", "-ex", "break KooRemapper::ModelAssembler::verifyCarryoverOutput",
                                "-ex", "run", "-ex", "shell '%s' -I swap.py" % sys.executable, "-ex", "continue", "--args", b, OP, "a.yaml"], cwd=dd, capture_output=True, text=True,
                               timeout=900, encoding="utf-8", errors="replace")
            out = p.stdout + p.stderr
        if "Breakpoint 1, " not in out or (old and "SWAPPED" not in out):
            print("  %s SKIP — gdb 로 verifyCarryoverOutput 앞에 멈추지 못했다(gdb 없음 · 심볼 없는 바이너리 · ptrace 막힘)" % tag[:3])
            continue
        rp = os.path.join(dd, "out_carryover.json")
        rep = json.load(open(rp, encoding="utf-8")) if os.path.exists(rp) else {}
        bad = [x["detail"] for x in rep.get("problems", []) if x["kind"] == "verify"]
        ok = rep.get("ok") is False and len(bad) == 1 and why in bad[0] and not os.path.exists(os.path.join(dd, "out.k")) if old else rep.get("ok") is True and os.path.exists(os.path.join(dd, "out.k"))
        check(tag + (" 을 바꾸면 verify · 덱을 쓰지 않는다" if old else ""), ok, (bad, rep.get("ok"), out[-300:]))


# ── P 둘째 검토(12-22) ───────────────────────────────────────────────────────
LONG_TAIL = [7, "0.9"]   # _LONG 층 카드의 PLYID · SHRFAC — 짧은 꼴로 읽으면 둘째 층(MID2 · THICK2)이 된다


def layup(pid, thicks, opt="", title="part 4", card2=False, long_form=False):
    """*PART_COMPOSITE 블록 — 층마다 (MID 1, 두께). 층 카드 한 줄에 둘(_LONG 은 하나)"""
    L = ["*PART_COMPOSITE" + opt, title] + (["OPTCARD   " + "%10d" % 103] if card2 else []) + [fields(pid, 2, "0.8", "0.0")]
    if "_CONTACT" in opt:
        L += [fields(1, "0.9", "0.0", "0.0", 1, "0.7")]   # FS FD DC VC OPTT SFT — 층 카드로 읽으면 두께가 는다
    step = 1 if "_LONG" in opt else 2
    for k in range(0, len(thicks), step):
        L += [fields(*[v for t in thicks[k:k + step] for v in (1, t, "0.0", None)] + LONG_TAIL * (step == 1))]
    return L


def plied(plies, opt=""):
    """요소마다 층을 실은 셸 — *ELEMENT_SHELL_COMPOSITE(_LONG). plies 는 층 카드 줄들의 (MID, 두께) 목록"""
    tail = LONG_TAIL * ("_LONG" in opt)
    return lambda es: ["*ELEMENT_SHELL_COMPOSITE" + opt] + [l for e in elem_lines(es) for l in [e] + [fields(*[v for t in row for v in (1, t, "0.0", None)] + tail) for row in plies]]


def wide(lines):
    """그 블록만 20 칸(키워드 끝의 +) — 제목 줄은 그대로"""
    return [lines[0] + " +", lines[1]] + ["".join("%20s" % l[i:i + 10].strip() for i in range(0, len(l), 10)) for l in lines[2:]]


def morph_section(b, name, t_new, *new, elem=None):
    """옛 셸 파트 4(y 3 · 섹션 5 · T1 0.2)의 두께를 t_new 로 바꾸는 계획(판 2 — 0 변위 모프 + 새 섹션 카드 20)"""
    d = with_plate(["*SECTION_SHELL_TITLE", "sec five", fields(5, 2), fields(*["0.2"] * 4)], 3.0, elem=elem, places=((1, -9.0), (2, 20.0), (3, 30.0)))
    text, ids = d.text(), list(range(500, 509))
    blob = struct.pack("<9I", *ids) + b"\0" * 4 + struct.pack("<27d", *([0.0] * 27)) + bytes([1] * 9)
    card = ("\n".join(["*KEYWORD", "*SECTION_SHELL_TITLE", "sec five", fields(20, 2), fields(*["%g" % t_new] * 4), "*END"]) + "\n").encode()
    field = {"file": "field_4.bin", "nodes": 9, "bytes": len(blob), "surface_nodes": 9, "max_disp": 0.0, "thickness": {"old": 0.2, "new": t_new},
             "layout": [{"name": "node", "dtype": "<u4", "offset": 0, "count": 9}, {"name": "disp", "dtype": "<f8", "offset": 40, "shape": [9, 3], "unit": "mm"},
                        {"name": "kind", "dtype": "<u1", "offset": 256, "count": 9, "shared_bit": 8}],
             "new_section": {"secid": 20, "thickness": t_new, "file": "section_4.k", "why": "두께가 바뀌었다"}, "faces": 1, "dropped_directions": 0, "projection_fallbacks": 0,
             "kinds": {}, "face_pairs": {}, "solver": {}, "check": {"ok": True}}
    added, fs = [], {"field_4.bin": blob, "section_4.k": card}
    for row, f in new:
        added.append(row)
        fs.update(f)
    places = {p: place_of(d, p) for p in d.pids}
    places[4] = {"node": [500, 508], "node_count": 9, "elem": [500, 503], "elem_count": 4, "contiguous": True, "secid": 5, "mid": 1}
    plan = make_plan(text.encode(), d.pids_all, added, fs, rows={4: {"action": "morph", "field": field}}, maxima=(9999, 9999, 99, 19, 99), v2={"includes": [], "places": places})
    plan["summary"] = {"actions": {"keep": 3, "morph": 1}, "added": len(added), "fields": 1, "fragments": len(added), "sections": 1, "failed": 0}
    return run_case(b, name, text, plan, fs, "new_part_contacts: inherit\n")


def part_p(b):
    print("P 둘째 검토 — 빈 제목 세트 · 접힌 요소 · 층 두께 · 모르는 두께 · 절점 줄 카드")
    pair5 = contact("AUTOMATIC_SURFACE_TO_SURFACE", 5, 2, 2, 3, cid=3)
    damp = ["*DAMPING_PART_MASS_SET", fields(5, 1)]
    T5, TG = ["*SET_PART_LIST_TITLE", "", fields(5), fields(1, 3)], ["*SET_PART_LIST_GENERATE_TITLE", "", fields(5), fields(1, 1, 3, 3)]
    for tag, src, add in (("P-1 목록", T5, fields(10)), ("P-2 범위", TG, fields(10, 10)), ("P-3 제목 앞뒤에 주석", [T5[0], "$ t", "", "$ sid", fields(5), "$ m", fields(1, 3), "$ end"], fields(10)),
                          ("P-4 SID 뒤 빈 줄", [T5[0], "", fields(5), "", fields(1, 3), ""], fields(10))):
        old = bare(src)
        while old and not old[-1]:
            old = old[:-1]
        sid = 2
        rc, out, rep, o = go(b, tag[:3], Deck_with(src + pair5 + damp))
        sets = [[l for l in x] for x in blocks(o, "*SET_PART")]
        want = old[:sid] + [fields(6)] + old[sid + 1:] + [add]
        check(tag + " — 제목이 빈 세트를 베끼면 SID 만 바뀐다(멤버 그대로)", rc == 0 and len(sets) == 2 and [l for l in sets[0] if l] == [l for l in old if l] and sets[1] == want and
              blocks(o, "*CONTACT_")[0][2][:10] == fields(6), (out[-300:], sets, want))
        rc, out, rep, o = go(b, tag[:3] + "a", Deck_with(src + pair5))
        got = blocks(o, "*SET_PART")
        check(tag + " — 접촉만 쓰는 빈 제목 세트에는 더한다", rc == 0 and len(got) == 1 and [l for l in got[0] if l] == [l for l in old + [add] if l] and
              contacts_of(rep)["inherited"][0]["how"] == "set_add", (out[-300:], got))
    rc, out, rep, o = go(b, "p5", Deck_with(T5 + contact("AUTOMATIC_SURFACE_TO_SURFACE", 1, 5, 3, 2, cid=3)))
    check("P-5 이중 짝의 새 세트", rc == 0 and blocks(o, "*SET_PART") == [T5, [T5[0], "", fields(6), fields(1, 3), fields(10)]] and
          [x[2][:20] for x in blocks(o, "*CONTACT_")] == [fields(1, 5), fields(10, 6)], (out[-300:], blocks(o, "*SET_PART")))
    rc, out, rep, o, d, same = include_case(b, "p6", pair5, T5)
    check("P-6 인클루드 세트를 주 덱에", rc == 0 and same and blocks(o, "*SET_PART") == [[T5[0], "", fields(6), fields(1, 3), fields(10)]], (out[-300:], blocks(o, "*SET_PART")))

    # 접힌 육면체 — 온전한 것과 같은 이웃 · 같은 거리. 새 파트는 요소 하나(접힌 요소의 면이 곧 닿는 면이다)
    tied = contact("TIED_SURFACE_TO_SURFACE", 1, 2, 3, 3, cid=3)
    for tag, folds, gap in (("P-7 닿는 쪽 모서리를 접음", ((4, 5),), 0.0), ("P-8 먼 쪽 모서리를 접음", ((7, 6),), 0.0), ("P-9 두 모서리를 엇갈려 접음", ((4, 5), (3, 7)), 0.0),
                            ("P-10 접힌 요소 · 0.3 떨어짐", ((7, 6),), 0.3)):
        ns, es = cube(10, 1.0, 1000, 1000, y=1.0 + gap, n=1)
        v = list(es[0][2])
        for a, c in folds:
            v[a] = v[c]
        ns = {k: x for k, x in ns.items() if k in v}
        rc, out, rep, o = go(b, tag[:4].strip(), Deck_with([]), new_part(10, 1, ns, [(1000, 10, v)]))
        check(tag + " — 이웃을 온전한 요소처럼 본다", rc == 0 and touches(rep) == ([] if gap else [1, 2]) and whats(rep) == [], (out[-300:], contacts_of(rep)))
        rc, out, rep, o = go(b, tag[:4].strip() + "t", Deck_with(tied, places=((1, -9.0), (2, 1.0), (3, 30.0))), new_part(10, 1, ns, [(1000, 10, v)]))
        got = contacts_of(rep)["inherited"]
        check(tag + " — 묶음의 거리", rc == 0 and len(got) == 1 and (abs((got[0]["gap_mm"] or 0) - gap) < 1e-6 and (got[0]["gap_mm"] is None) is (gap == 0)), (out[-300:], contacts_of(rep)))
    ns, es = cube(10, 1.0, 1000, 1000, y=1.0)
    v = list(es[0][2])
    gone, v[7] = v[7], v[6]
    es = [(es[0][0], 10, v)] + es[1:]
    rc, out, rep, o = go(b, "p11", Deck_with([]), new_part(10, 1, ns, es))
    check("P-11 여덟 요소 가운데 하나만 접혔다", rc == 0 and touches(rep) == [1, 2], (out[-300:], contacts_of(rep)))

    # 옛 셸의 두께 — 판(파트 4)은 y 3 · 새 파트 윗면 y 2.5. 묶음의 gap_mm 이 0.5 − 두께 / 2 다
    away = ((1, -9.0), (2, 20.0), (3, 30.0))
    t4 = contact("TIED_SURFACE_TO_SURFACE", 1, 4, 3, 3, cid=3)

    def gap4(name, part, elem=None, extra=(), tie=t4):
        ns, es = plate(4, 3.0, 500, 500)
        d = Deck_with(["*NODE"] + node_lines(ns) + (elem(es) if elem else ["*ELEMENT_SHELL"] + elem_lines(es)) + part + list(extra) + tie, places=away)
        d.pids_all = d.pids + [4]
        rc, out, rep, o = go4(b, name, d, far(gap=0.5))
        got = contacts_of(rep).get("inherited") or [{"gap_mm": -1}]
        return rc, got[0]["gap_mm"], touches(rep), whats(rep), out[-300:]
    is1 = lambda r: r[0] == 0 and r[1] is not None and abs(r[1] - 0.1) < 1e-6
    P4 = ["*PART"] + part_lines(4, 5)
    for tag, part, elem, extra in (
            ("P-12 *PART_COMPOSITE", layup(4, ("0.3", "0.5")), None, []), ("P-13 층 셋(둘째 줄)", layup(4, ("0.3", "0.3", "0.2")), None, []),
            ("P-14 선택 카드(OPTCARD)", layup(4, ("0.3", "0.5"), card2=True), None, []), ("P-15 _CONTACT", layup(4, ("0.3", "0.5"), "_CONTACT"), None, []),
            ("P-16 _LONG", layup(4, ("0.3", "0.3", "0.2"), "_LONG"), None, []), ("P-17 빈 제목", layup(4, ("0.3", "0.5"), title=""), None, []),
            ("P-18 *ELEMENT_SHELL_COMPOSITE — 섹션 T1 을 덮는다", P4, plied([("0.3", "0.5")]), shell_section(5, 0.01)),
            ("P-19 층 줄 둘", P4, plied([("0.3", "0.3"), ("0.2",)]), shell_section(5, 0.01)),
            ("P-20 _COMPOSITE_LONG", P4, plied([("0.3",), ("0.5",)], "_LONG"), shell_section(5, 0.01)),
            ("P-21 요소 두께가 *PART_COMPOSITE 의 층을 덮는다", layup(4, ("0.1", "0.1")),
             lambda es: ["*ELEMENT_SHELL_THICKNESS"] + [l for e in elem_lines(es) for l in (e, "%16.4f" % 0.8 * 4)], []),
            ("P-22 요소 두께가 0 인 모서리는 층의 합", layup(4, ("0.3", "0.5")),
             lambda es: ["*ELEMENT_SHELL_THICKNESS"] + [l for e in elem_lines(es) for l in (e, "%16.4f" % 0.8 * 2 + "%16.4f" % 0 * 2)], []),
            ("P-42 이 블록만 20 칸(키워드 끝의 +)", wide(layup(4, ("0.3", "0.5"))), None, [])):
        r = gap4(tag[:4], part, elem, extra)
        check(tag + " — 층 합 0.8 의 절반을 뺀 거리 0.1", is1(r) and r[2] == [] and "touch_unmeasured" not in r[3], r)

    def tri(es):
        out = ["*ELEMENT_SHELL_THICKNESS"]
        for k, (e, p, n) in enumerate(es):
            for q, m in enumerate(([n[0], n[1], n[2], n[2]], [n[0], n[2], n[3], n[3]])):
                out += elem_lines([(500 + 2 * k + q, p, m)]) + ["%16.4f" % 0.8 * 3]
        return out
    r = gap4("p23", P4, tri, shell_section(5, 0.1))
    check("P-23 삼각 셸은 THIC1-3 의 평균(빈 THIC4 를 섹션 두께로 넣지 않는다)", is1(r), r)

    # 두께를 정말 모르는 셸 — 닿은 것으로 짚지도 넘기지도 않고 한 줄
    for tag, part, elem, extra in (("P-24 T1 0", P4, None, ["*SECTION_SHELL", fields(5, 2), fields("0.0")]), ("P-25 층 두께가 매개변수", layup(4, ("0.3", "&t")), None, []),
                                   ("P-26 섹션 카드가 없다", P4, None, []), ("P-43 층의 재질이 매개변수(그 층을 빼고 더하지 않는다)", layup(4, ("0.3", "0.1"))[:-1] + [fields("&m", "0.3", "0.0", None, 1, "0.1")], None, []),
                                   ("P-44 요소 층의 재질이 매개변수", P4, lambda es: ["*ELEMENT_SHELL_COMPOSITE"] + [l for e in elem_lines(es) for l in (e, fields("&m", "0.3", "0.0", None, 1, "0.1"))], shell_section(5, 0.01))):
        r = gap4(tag[:4], part, elem, extra, tie=[])
        check(tag + " — touch_unmeasured 한 줄", r[0] == 0 and r[2] == [] and r[3] == ["touch_unmeasured"], r)
    zero = ["*SECTION_SHELL", fields(5, 2), fields("0.0")]
    rc, out, rep, o = go4(b, "p27", with_plate(zero, 3.0, places=away), far(gap=0.5))
    rv = [r for r in contacts_of(rep)["review"] if r["what"] == "touch_unmeasured"]
    check("P-27 그 줄은 모르는 PID · 가장 가까운 거리 · 상대를 적는다 · 닿음 경고는 없다", rc == 0 and len(rv) == 1 and rv[0]["other"] == 4 and "PID 4 " in rv[0]["why"] and
          "까지 0.5" in rv[0]["why"] and not warned(rep, "new_part_touch_no_contact"), (rv, rep.get("warnings")))
    for tag, extra, y, want in (("P-28 전체 접촉이 받으면 적지 않는다", zero + WHOLE, 3.0, None), ("P-29 닿은 셸은 닿았다고 · 두께를 모른다고", zero, 2.5, "두께를 모르는 셸은 0 으로 쟀다")):
        rc, out, rep, o = go4(b, tag[:4], with_plate(extra, y, places=away), far(gap=0.5))
        check(tag, rc == 0 and "touch_unmeasured" not in whats(rep) and (touches(rep) == [4] and want in why_of(rep, "old_part_touch")[0] if want else touches(rep) == []), contacts_of(rep))
    rc, out, rep, o = go4(b, "p30", with_plate(shell_section(5, 0.2), 3.0, places=away), far(gap=0.5))
    check("P-30 두께를 알면 적지 않는다", rc == 0 and whats(rep) == [] and touches(rep) == [], contacts_of(rep))
    d = with_plate(zero, 3.0, places=away)
    for k in range(9):
        ns, es = plate(40 + k, 4.0 + k, 600 + 10 * k, 600 + 10 * k)
        d.extra += ["*NODE"] + node_lines(ns) + ["*ELEMENT_SHELL"] + elem_lines(es) + ["*PART"] + part_lines(40 + k, 5)
        d.pids_all.append(40 + k)
    rc, out, rep, o = go4(b, "p31", d, far(gap=0.5))
    y = why_of(rep, "touch_unmeasured")
    check("P-31 모르는 셸이 많아도 한 줄 — 여덟까지 적고 모두 몇 개인지", rc == 0 and len(y) == 1 and "46 … 모두 10 개" in y[0] and "47" not in y[0] and "가장 가까운 PID 4 까지 0.5" in y[0], y)
    ns, es = plate(10, 1.45, 1000, 1000)
    r1 = go(b, "p32", Deck_with(zero), new_part(10, 1, ns, es, secid=5, shell=True))
    r2 = go(b, "p32w", Deck_with(zero + WHOLE), new_part(10, 1, ns, es, secid=5, shell=True))
    check("P-32 새 파트 자신의 두께를 모르면 그렇다고 한 줄 · 전체 접촉이 받으면 없다", why_of(r1[2], "touch_unmeasured") == ["새 파트의 셸 두께를 몰라 0 으로 쟀다 — 닿는 옛 파트가 더 있을 수 있다"] and
          touches(r1[2]) == [] and whats(r2[2]) == [], (r1[1][-300:], contacts_of(r1[2]), contacts_of(r2[2])))
    ns, es = plate(4, 3.0, 2000, 2000)
    data = fragment(4, ns, es, 5, 1, True)
    d = with_plate(zero, 3.0, places=away)
    text = d.text()
    row, fs = far(gap=0.5)
    fs["fragment_4.k"] = data
    rc, out, rep, o = run_case(b, "p33", text, make_plan(text.encode(), d.pids_all, [row], fs, rows={4: {"action": "remesh", "fragment": frag_head("fragment_4.k", data, 4, ns, es, 5, 1)}}), fs,
                               "new_part_contacts: inherit\n")
    check("P-33 이 계획이 바꿔 넣는 셸의 두께를 몰라도 적는다", rc == 0 and whats(rep) == ["touch_unmeasured"] and "PID 4 " in why_of(rep, "touch_unmeasured")[0], (out[-300:], contacts_of(rep)))

    # 이 계획이 바꾼 섹션 두께 · 새 셸의 두께가 이웃 상자를 넓힌다
    beta0 = lambda es: ["*ELEMENT_SHELL_BETA"] + [l for e in elem_lines(es) for l in (e, "%16.4f" % 0 * 5)]
    for tag, t, want, elem in (("P-34 섹션 두께를 0.2 → 1.0 으로 바꾸는 계획 — 바뀐 두께로 닿는다", 1.0, [4], None), ("P-35 0.2 → 0.6 이면 0.2 떨어졌다", 0.6, [], None),
                               ("P-45 요소 두께 칸이 모두 0 이면 바뀐 섹션 두께를 따른다", 1.0, [4], beta0)):
        rc, out, rep, o = morph_section(b, tag[:4], t, far(gap=0.5), elem=elem)
        check(tag, rc == 0 and touches(rep) == want, (out[-500:], contacts_of(rep)))
    ns, es = plate(10, 2.0, 1000, 1000)
    for tag, t, want in (("P-36 새 셸 t 2 · 중립면이 1.0 위", 2.0, [1, 2]), ("P-37 새 셸 t 1.8", 1.8, [])):
        rc, out, rep, o = go(b, tag[:4], Deck_with(shell_section(5, t)), new_part(10, 1, ns, es, secid=5, shell=True))
        check(tag + " — 상자 고르기도 새 셸의 두께를 더한다", rc == 0 and touches(rep) == want, contacts_of(rep))

    # 절점 줄 카드 — 절점 번호가 파트 세트 번호와 같아도 세트를 쓰는 것이 아니다
    S5 = ["*SET_PART_LIST", fields(5), fields(1, 3)]
    for kw, cards in (("*INITIAL_TEMPERATURE_NODE", [fields(5, "300.0")]), ("*BOUNDARY_TEMPERATURE_NODE", [fields(5, 0, "300.0")]), ("*LOAD_THERMAL_CONSTANT_NODE", [fields(5, "300.0")]),
                      ("*LOAD_THERMAL_VARIABLE_NODE", [fields(5, "1.0", "300.0", 5)]), ("*CONSTRAINED_LINEAR_GLOBAL", [fields(5), fields(3, 1, "1.0"), fields(5, 1, "-1.0")]),
                      ("*CONSTRAINED_LINEAR_LOCAL", [fields(5), fields(3, 1, 0, "1.0"), fields(5, 1, 0, "-1.0")]),
                      ("*CONSTRAINED_INTERPOLATION", [fields(1, 5, 123, 0, 0), fields(3, 123, "1.0")])):
        rc, out, rep, o = go(b, "p38" + kw[1:], Deck_with(S5 + pair5 + [kw] + cards))
        check("P-38 %s 의 절점 5 는 세트 5 가 아니다 — card_unread 없음 · 세트에 더한다" % kw, rc == 0 and "card_unread" not in whats(rep) and
              [e["how"] for e in contacts_of(rep)["inherited"]] == ["set_add"], (out[-300:], contacts_of(rep)))

    # 초기 속도 — 절점 세트가 새 파트의 앞 절점까지만 담는다(새 파트의 절점은 1000 ~ 1026)
    for tag, hi, want in (("P-39 1 ~ 1010 — 새 파트의 일부만", 1010, 1), ("P-40 1 ~ 1026 — 모두", 1026, 0)):
        rc, out, rep, o = go(b, tag[:4], Deck_with(WHOLE + ["*SET_NODE_LIST_GENERATE", fields(30), fields(1, hi), "*INITIAL_VELOCITY", fields(30), fields("1.0", "0.0", "0.0")]))
        check(tag, rc == 0 and len(warned(rep, "new_part_no_initial_velocity")) == want and whats(rep).count("missing_in_card") == want, (contacts_of(rep), rep.get("warnings")))
    ns, es = plate(4, 3.0, 500, 500)
    d = Deck_with(["*NODE"] + node_lines(ns) + ["*ELEMENT_SHELL"] + elem_lines(es) + layup(4, ("0.3", "0.7")) + contact("TIED_SURFACE_TO_SURFACE", 1, 0, 3, 5, cid=3), places=away)
    d.pids_all = d.pids + [4]
    rc, out, rep, o = go4(b, "p41", d, far(gap=0.5))
    check("P-41 모든 파트를 상대로 묶을 때 *PART_COMPOSITE 로 정의한 파트도 상대다", rc == 0 and contacts_of(rep)["inherited"] and contacts_of(rep)["inherited"][0]["gap_mm"] is None, (out[-300:], contacts_of(rep)))


def main():
    global TMP
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    b = os.path.abspath(sys.argv[1])
    TMP = tempfile.mkdtemp(prefix="npc_")
    try:
        for f in (part_a, part_b, part_b2, part_c, part_d, part_e, part_f, part_g, part_h, part_i, part_j, part_k, part_l, part_m, part_n, part_o, part_p):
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
