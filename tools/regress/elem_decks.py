#!/usr/bin/env python3
# 요소 시험들이 같이 쓰는 도우미 — 자리로 절점을 나눠 갖는 작은 덱 짓기(폭 넷) · 실행 · 산출 읽기
import os
import shutil
import subprocess
import tempfile

HEXP = ((0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1))
HEXM = ((0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7))   # N9 ~ N20 의 두 코너
TETM = ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))                                                   # N5 ~ N10
QUADM = ((0, 1), (1, 2), (2, 3), (3, 0))
SIX = ((0, 1, 2, 6), (0, 2, 3, 6), (0, 3, 7, 6), (0, 7, 4, 6), (0, 4, 5, 6), (0, 5, 1, 6))               # 육면체 하나 → 사면체 여섯(이웃과 면이 맞는다)
FMTS = {"표준": (8, 10, "*KEYWORD"), "I10": (10, 10, "*KEYWORD I10=Y"), "LONG": (20, 20, "*KEYWORD LONG=Y"), "쉼표": (0, 0, "*KEYWORD")}
STEEL = ["*MAT_ELASTIC", ("c", 1, "7.85e-9", "210000.0", "0.3")]


class Grid:
    """절점 — 같은 자리는 같은 번호"""

    def __init__(self):
        self.ids, self.pts = {}, []

    def node(self, p):
        k = tuple(round(c, 7) for c in p)
        if k not in self.ids:
            self.ids[k] = len(self.pts) + 1
            self.pts.append((len(self.pts) + 1, tuple(p)))
        return self.ids[k]

    def hexa(self, x, y, z, dx=1, dy=1, dz=1):
        return [self.node((x + a * dx, y + b * dy, z + c * dz)) for a, b, c in HEXP]

    def quad(self, x, y, z, dx=1, dy=1):
        return [self.node((x + a * dx, y + b * dy, z)) for a, b in ((0, 0), (1, 0), (1, 1), (0, 1))]

    def mids(self, ns, edges=HEXM):
        P = dict(self.pts)
        return [self.node(tuple((P[ns[a]][j] + P[ns[b]][j]) / 2 for j in range(3))) for a, b in edges]


def deck(cards, pts, fmt="표준"):
    """cards — 글(키워드 · 제목)이나 ("e", 번호 …)(요소 줄 폭) · ("c", 칸 …)(카드 폭). pts — Grid 나 [(번호, 자리)]"""
    ew, cw, head = FMTS[fmt]
    out = [head]
    for c in cards:
        if isinstance(c, str):
            out.append(c)
        elif not ew:
            out.append(",".join(str(v) for v in c[1:]))
        else:
            out.append("".join("%*s" % (ew if c[0] == "e" else cw, v) for v in c[1:]))
    out.append("*NODE")
    for n, p in (pts.pts if isinstance(pts, Grid) else pts):
        out.append("%d,%.10g,%.10g,%.10g" % ((n,) + tuple(p)) if not ew else "%*d" % (ew, n) + "".join("%*.9g" % (20 if ew == 20 else 16, v) for v in p))
    return "\n".join(out + ["*END", ""])


def rows(eid, pid, ns, two=False):
    """요소 카드 — 한 줄(번호 · 파트 · 절점)이나 두 줄 꼴(절점은 열씩)"""
    if not two:
        return [("e", eid, pid) + tuple(ns)]
    return [("e", eid, pid)] + [("e",) + tuple(ns[i:i + 10]) for i in range(0, len(ns), 10)]


class Deck:
    """산출 덱 — nodes {번호: 자리} · elems {EID: (키워드, PID, 절점)} · secs {SECID: (키워드, ELFORM)} · parts {PID: (키워드, SECID, MID)} · secn(섹션 카드 수)"""

    def __init__(self, path):
        text = open(path, encoding="utf-8", errors="replace").read()
        self.text, self.nodes, self.elems, self.secs, self.parts, self.secn, self.extra = text, {}, {}, {}, {}, 0, {}
        head = next((l for l in text.splitlines() if l.startswith("*KEYWORD")), "")
        ew, cw = (20, 20) if "LONG=Y" in head else (10, 10) if "I10=Y" in head else (8, 10)
        blocks = []
        for l in text.splitlines():
            if l[:1] == "$":
                continue
            if l[:1] == "*":
                blocks.append((l.split()[0], []))
            elif blocks:
                blocks[-1][1].append(l)

        def cut(l, w):
            return [v.strip() for v in l.split(",")] if "," in l else [l[i:i + w].strip() for i in range(0, len(l.rstrip()), w)]

        def num(v):
            try:
                return int(float(v))
            except ValueError:
                return 0
        for kw, L in blocks:
            if kw.startswith("*SECTION"):
                step = (2 if kw.startswith(("*SECTION_SHELL", "*SECTION_TSHELL")) or kw.endswith("_PERI") else 1) + kw.endswith("_TITLE")
                for i in range(int(kw.endswith("_TITLE")), len(L), step):
                    f = [num(v) for v in cut(L[i], cw)[:2]] + [0, 0]
                    self.secs[f[0]] = (kw.replace("_TITLE", ""), f[1])
                    self.secn += 1
            elif kw.startswith("*PART"):
                for i in range(1, len(L) if kw in ("*PART", "*PART_TITLE") else 2, 2):
                    f = [num(v) for v in cut(L[i], cw)[:3]] + [0, 0, 0]
                    self.parts[f[0]] = (kw, f[1], f[2])
            elif kw == "*NODE":
                for l in L:
                    if l.strip():
                        f = cut(l, ew) if "," in l else [l[:ew]] + [l[ew + k * (20 if ew == 20 else 16):ew + (k + 1) * (20 if ew == 20 else 16)] for k in range(3)]
                        self.nodes[int(f[0])] = tuple(float(v or 0) for v in f[1:4])
        for kw, L in blocks:
            if not kw.startswith("*ELEMENT_"):
                continue
            L = [l for l in L if l.strip()]
            i = 0
            while i < len(L):
                f = [num(v) for v in cut(L[i], ew)]
                i += 1
                eid, pid, ns = f[0], f[1], f[2:]
                if not ns:
                    ef = self.elform(pid)
                    need = 20 if "_H20" in kw else 8 if "TOH" in kw or "TOTET" in kw else {23: 20, 16: 10, 17: 10, 26: 15, 24: 27}.get(ef, 8)
                    while len(ns) < need and i < len(L):
                        ns += [num(v) for v in cut(L[i], ew)]
                        i += 1
                if "_ORTHO" in kw:
                    self.extra[eid] = [[float(v) for v in cut(l, 16)[:3]] for l in L[i:i + 2]]
                    i += 2
                self.elems[eid] = (kw, pid, tuple(n for n in ns if n))

    def elform(self, pid):
        return self.secs.get(self.parts.get(pid, ("", 0, 0))[1], ("", 0))[1]

    def shape(self):
        """번호를 뺀 꼴 — 요소(키워드 · 파트 · 절점 자리) · 파트(키워드 · 섹션의 키워드와 ELFORM)"""
        at = {n: tuple(round(v, 5) + 0.0 for v in p) for n, p in self.nodes.items()}
        E = sorted((kw, pid, tuple(at.get(n, ("없는 절점", n)) for n in ns)) for kw, pid, ns in self.elems.values())
        return E, sorted((p, kw) + self.secs.get(s, ("없음", 0)) for p, (kw, s, _) in self.parts.items())

    def of(self, pid):
        return {e: v for e, v in self.elems.items() if v[1] == pid}

    def twins(self):
        """같은 자리의 절점 짝"""
        seen, out = {}, []
        for n, p in sorted(self.nodes.items()):
            k = tuple(round(v, 6) + 0.0 for v in p)
            if k in seen:
                out.append((seen[k], n))
            seen.setdefault(k, n)
        return out

    def loose(self):
        """어느 요소도 쓰지 않는 절점"""
        used = {n for _, _, ns in self.elems.values() for n in ns}
        return sorted(set(self.nodes) - used)


class Case:
    """임시 폴더 하나와 점검 목록"""

    def __init__(self, binary, name):
        self.b, self.d, self.fails, self.n = os.path.abspath(binary), tempfile.mkdtemp(prefix=name + "_"), [], 0

    def check(self, name, cond, detail=""):
        self.n += 1
        print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
        if not cond:
            self.fails.append("%s   %s" % (name, str(detail).strip()[:900]))
        return bool(cond)

    def path(self, name):
        return os.path.join(self.d, name)

    def put(self, name, text):
        with open(self.path(name), "w", encoding="utf-8") as f:
            f.write(text)

    def run(self, *args):
        r = subprocess.run([self.b] + [str(a) for a in args], cwd=self.d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout + r.stderr

    def op(self, model, ops, out="out", cmd="assemble", extra=""):
        """산출을 지우고 한 번 돌린다 → (rc, 글, 산출 Deck 이나 None)"""
        if os.path.exists(self.path(out + ".k")):
            os.remove(self.path(out + ".k"))
        self.put("a.yaml", "base_model: %s\noutput: %s\n%soperations:\n%s" % (model, out, extra, ops))
        rc, log = self.run(cmd, "a.yaml")
        return rc, log, Deck(self.path(out + ".k")) if os.path.exists(self.path(out + ".k")) else None

    def strict(self, name="out.k"):
        return self.run("info", name, "--strict")[0]

    def both(self, model, first, second):
        """한 번에 · 두 걸음 — ((rc, 글, 덱), (rc, 글, 덱))"""
        one = self.op(model, first + second, "one")
        a = self.op(model, first, "mid")
        two = self.op("mid.k", second, "two") if a[0] == 0 else a
        return one, two

    def done(self):
        shutil.rmtree(self.d, ignore_errors=True)
        print("\n%s — %d 항 · 실패 %d" % ("FAIL" if self.fails else "ALL PASS", self.n, len(self.fails)))
        for f in self.fails:
            print("  -", f)
        return 1 if self.fails else 0


def elform(ef, pid=1):
    return "  - type: elform\n%s    target_elform: %s\n" % ("    target_pid: %d\n" % pid if pid else "", ef)


def step(op, pid=1, **keys):
    return "  - type: %s\n%s%s" % (op, "    target_pid: %d\n" % pid if pid else "", "".join("    %s: %s\n" % kv for kv in keys.items()))


def warned(log, *words):
    """[WARN] 한 줄에 낱말이 다 있나"""
    return any("[WARN]" in l and all(w in l for w in words) for l in log.splitlines())
