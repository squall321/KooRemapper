#!/usr/bin/env python3
# relaxbundle · relaxjudge · statetransfer 시험이 같이 쓰는 도우미 — 눌린 적층 덱(판 · 테이프 · 폼 · 테이프 · 판 + 멀리 있는 부품), dynain, 명령 돌리기
import json
import os
import shutil
import subprocess
import tempfile

NX = NY = 6                      # 층마다 요소 수
SIDE = 6.0                       # 한 변(mm)
# pid: (이름, 아래 z, 위 z, 재질)
LAYERS = {10: ("plate_low", 0.0, 0.8, 1), 20: ("tape_low", 0.8, 0.85, 2), 30: ("foam", 0.85, 1.25, 3), 40: ("tape_up", 1.25, 1.3, 2), 50: ("plate_up", 1.3, 2.1, 1)}


def c10(*v):
    return "".join("%10s" % x for x in v)


def node(n, p):
    return "%8d%16.9E%16.9E%16.9E" % ((n,) + tuple(p))


def elem(e, pid, ns):
    return "%8d%8d" % (e, pid) + "".join("%8d" % n for n in ns)


class Block:
    """축에 나란한 육면체 묶음 — 절점 n0 부터, 요소 e0 부터"""

    def __init__(self, pid, n0, e0, lo, hi, div):
        self.pid, self.nodes, self.elems = pid, {}, {}
        nx, ny, nz = div
        at = lambda i, j, k: n0 + i + (nx + 1) * (j + (ny + 1) * k)
        for k in range(nz + 1):
            for j in range(ny + 1):
                for i in range(nx + 1):
                    self.nodes[at(i, j, k)] = tuple(lo[q] + (hi[q] - lo[q]) * t / d for q, (t, d) in enumerate(((i, nx), (j, ny), (k, nz))))
        for k in range(nz):
            for j in range(ny):
                for i in range(nx):
                    self.elems[e0 + len(self.elems)] = [at(i, j, k), at(i + 1, j, k), at(i + 1, j + 1, k), at(i, j + 1, k),
                                                        at(i, j, k + 1), at(i + 1, j, k + 1), at(i + 1, j + 1, k + 1), at(i, j + 1, k + 1)]


def stack():
    """{pid: Block} — 다섯 층"""
    return {pid: Block(pid, 1000 * pid, 1000 * pid, (0, 0, z0), (SIDE, SIDE, z1), (NX, NY, 1)) for pid, (_, z0, z1, _) in LAYERS.items()}


MATS = ["*MAT_ELASTIC", c10(1, "7.85E-9", "2.0E5", 0.3),
        "*MAT_ELASTIC", c10(2, "1.0E-9", 1.0, 0.45),
        "*MAT_LOW_DENSITY_FOAM", c10(3, "3.0E-10", 0.5, 7), c10("", "", "", "", "", "", 1.0),
        "*MAT_RIGID", c10(4, "7.85E-9", "2.0E5", 0.3), c10(1.0, 7, 7), c10("", ""),
        "*DEFINE_CURVE", c10(7), "%20s%20s" % (0.0, 0.0), "%20s%20s" % (0.5, 0.1), "%20s%20s" % (0.9, 2.0),
        "*SECTION_SOLID", c10(1, 1)]


def part(pid, name, mid):
    return ["*PART", name, c10(pid, 1, mid)]


def mesh(blocks):
    L = ["*NODE"]
    for b in blocks:
        L += [node(n, p) for n, p in b.nodes.items()]
    L.append("*ELEMENT_SOLID")
    for b in blocks:
        L += [elem(e, b.pid, ns) for e, ns in b.elems.items()]
    return L


def stress_card(eid, points, hist=()):
    """LARGE 1 — 적분점마다 여섯 응력과 이력 변수. dynain 이 내는 꼴(16칸 다섯 개씩)"""
    L = [c10(eid, len(points), len(hist), 1, 0)]
    for s in points:
        v = list(s) + [0.0] + list(hist)
        L += ["".join("%16.9E" % x for x in v[k:k + 5]) for k in range(0, len(v), 5)]
    return L


def dynain(blocks, shift, stress, hist=(), rows=(), extra=()):
    """이완이 끝난 상태 — shift(nid, xyz) → 새 자리, stress(eid) → 적분점 응력 목록. 솔버가 내는 파일처럼 *NODE · *ELEMENT 가 함께 든다"""
    L = ["*KEYWORD", "$ dynain", "*NODE"]
    for b in blocks:
        L += ["%8d%16.8E%16.8E%16.8E%8d%8d" % ((n,) + tuple(shift(n, p)) + (0, 0)) for n, p in b.nodes.items()]
    L.append("*ELEMENT_SOLID")
    for b in blocks:
        L += [elem(e, b.pid, ns) for e, ns in b.elems.items()]
    cards = [(e, stress(e)) for b in blocks for e in b.elems]
    if any(s for _, s in cards):
        L.append("*INITIAL_STRESS_SOLID")
        for e, s in cards:
            if s:
                L += stress_card(e, s, hist)
    if rows:
        L.append("*INITIAL_FOAM_REFERENCE_GEOMETRY")
        L += [node(n, p) for n, p in rows]
    return "\n".join(L + list(extra) + ["*END", ""])


class Runs:
    """임시 폴더와 점검 목록 — run(op, 파일들, 설정 글) → (끝 코드, 화면 글, stderr)"""

    def __init__(self, binary, name):
        self.bin, self.dir, self.fails, self.n = os.path.abspath(binary), tempfile.mkdtemp(prefix=name + "_"), [], 0

    def check(self, name, ok, detail=""):
        self.n += 1
        print("  %-104s %s" % (name, "OK" if ok else "FAIL"))
        if not ok:
            self.fails.append("%s   %s" % (name, str(detail).strip()[-900:]))

    def path(self, name):
        return os.path.join(self.dir, name)

    def write(self, name, text, newline=None):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8", newline=newline) as f:
            f.write(text)

    def text(self, name):
        with open(self.path(name), encoding="utf-8", errors="replace", newline="") as f:
            return f.read()

    def has(self, name):
        return os.path.exists(self.path(name))

    def json(self, name):
        return json.loads(self.text(name)) if self.has(name) else {}

    def fresh(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        os.makedirs(self.dir)

    def run(self, op, conf, name="c.yaml"):
        self.write(name, conf)
        r = subprocess.run([self.bin, op, name], cwd=self.dir, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        return r.returncode, r.stdout, r.stderr

    def done(self):
        shutil.rmtree(self.dir, ignore_errors=True)
        print("\n%s — %d 항" % ("ALL PASS" if not self.fails else "FAIL %d" % len(self.fails), self.n))
        for f in self.fails:
            print("  - " + f.replace("\n", " / "))
        return 1 if self.fails else 0


def fixed(line, widths):
    """고정 폭으로 자른 칸 — 공백으로 나누지 않는다(붙은 수가 있다)"""
    out, p = [], 0
    for w in widths:
        out.append(line[p:p + w].strip())
        p += w
    return out


def cards(text):
    """{키워드: [데이터 줄 목록, …]} — 주석을 뺀다"""
    out, cur = {}, None
    for l in text.replace("\r", "").split("\n"):
        if l.startswith("*"):
            cur = []
            out.setdefault(l.split()[0].upper(), []).append(cur)
        elif cur is not None and l and not l.startswith("$"):
            cur.append(l)
    return out


def node_table(text):
    return {int(f[0]): tuple(float(x) for x in f[1:4]) for b in cards(text).get("*NODE", []) for f in (fixed(l, (8, 16, 16, 16)) for l in b)}


def stress_table(text):
    """{eid: [적분점마다 여섯 응력]} 과 두 번 적힌 요소 — 고정 폭"""
    out, twice = {}, []
    for b in cards(text).get("*INITIAL_STRESS_SOLID", []):
        i = 0
        while i < len(b):
            eid, nint, nh, large = (int(x or 0) for x in fixed(b[i], (10,) * 4))
            i += 1
            pts = []
            for _ in range(nint):
                if large == 0:
                    pts.append([float(x or 0) for x in fixed(b[i], (10,) * 6)])
                    i += 1
                else:
                    n = 2 + max(0, -(-(nh - 3) // 5))
                    v = [float(x or 0) for l in b[i:i + n] for x in fixed(l, (16,) * 5)]
                    pts.append(v[:6])
                    i += n
            if eid in out:
                twice.append(eid)
            out[eid] = pts
    return out, twice
