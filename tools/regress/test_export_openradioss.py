#!/usr/bin/env python3
# export_solver target: openradioss — 다듬은 .k 를 따로 짠 리더로 되읽어, starter 가 말없이 다르게 읽는 자리마다 고쳐 적었는지 · 남긴 카드와 대장이 맞는지 본다
"""`export_solver` 의 OpenRadioss 대상 계약 (2026-12-22).

왜 이 시험이 있나.

  OpenRadioss starter 는 LS-DYNA 덱을 직접 읽는다. 그런데 종료 코드 0 으로 읽고도 말없이 다르게 푸는 자리가 여럿이라(어긋난 셸 줄을 버림 · 절점 카드의
  구속 칸을 버림 · 끝난 시간 곡선을 직선으로 늘임 · 강제 운동의 BIRTH 를 밀지 않음 · 강체가 섞인 구속 세트를 갈아치움 …) 그대로 넘기면 틀린 답이 돈다.
  자리마다 실제 starter 로 잰 결과가 근거다(src/export/rules/openradioss.inc 의 출처). starter 는 이 시험에 없으므로 여기서는 **고쳐 적은 글자**를 본다.

  A 메시 — 어긋난 칸 · 절점 순서가 돈 삼각 셸 · 2차 요소를 꼭짓점으로 · TC/RC 를 SPC 로 · 끝의 빈 줄
  B 곡선 — 해석보다 먼저 끝나는 곡선 뒤의 0 · BIRTH 만큼 민 새 곡선 · 재질 곡선은 그대로
  C 세트 — 강체 절점이 섞인 SPC · 강제 운동
  D 접촉 — 거절당하는 이름 · 열전달 카드 · 읽지 않는 칸을 말함
  E 섹션 · 재질 · 파트 — ELFORM -1 · -2 · 16 · 상태식을 쓰지 않는 파트 · 비어 있는 파트
  F 하중 · 쉼표 — 셸 세트 압력 · `1,,2`
  I 못 받는 재질은 그 값의 탄성으로 · 유리의 같은 자리 절점(덱의 글자까지) · 흐르는 파트와 그 접촉은 뺌 · 값을 못 읽으면 rc 1
  G 대장 — 뺀 카드는 파일에 없고 남긴 카드는 있다 · 종료 코드 · strict
  J 세트와 그것을 가리키는 카드 — 읽히는 꼴은 그대로, 못 읽는 꼴은 푼 목록, 뺀 세트를 가리키는 카드까지 뺌 · 이완 전용 곡선 · 국소 좌표계 · 상자
  L 못 내는 줄 — 파트 번호 없는 요소 · 없는 절점 · 못 읽은 절점 줄 · 앞의 겹친 정의는 대장만이 아니라 파일에서도 뺀다 · 넷째 절점이 빈 삼각 셸
  K 글자 꼴 — 20 칸 카드(+) · 쉼표 세트 · LONG 강제 운동 · 한 블록에 제목이 여럿 · 상대 쪽 두께
  M 변수 — *PARAMETER · _EXPRESSION 의 값을 쓰인 자리에 적는다(가리키는 카드 · 새 번호 · 정수 셈 · 지역 변수 · 풀지 못한 이름)
  O 정의 없는 변수 — 쓰는 카드를 블록째 빼고 이름을 말한다(쓰임의 꼴 · 정의의 꼴 · 가리키는 카드 · 빼면 요소가 서지 않는 카드 · 정의를 확인할 수 없는 덱)
  N 가리키는 것 — 파트 · 강체 · 절점 갈래 · _ID 하나에 카드가 여럿 · 한 블록에 강체가 여럿 · 두 번 정의한 번호
  O 읽지 않는 칸 — 보의 끝 풀림 · 좌표계 위의 좌표계 · 용접 벽 · 한 블록의 둘째 벽 · 보 단면(t 방향 두께 · 관 · 단위 길이 질량)
  U 재질의 빈 칸 — 0 으로 채움 · 0 도 기본값으로 읽지 않는 칸 · 비면 멈추는 칸 · 멈추는 쓰임
  U2 고무의 꼴(시편 치수 · N · DATA · 음수 PR · 점성)
  P2 새 번호 — 덱이 정수의 끝 번호를 써도 넘치지 않는다
  U3 카드 줄 끝의 주석 — 뗀다(제목의 `$` 는 글이다)
  R 옵션 붙은 *PART — 남는 이름 · 떼는 옵션 · 강체의 무게중심과 관성의 축 · 적층의 변형
  Q 걸 데를 잃은 카드 — 파트 세트를 잃은 중력 · & 뒤를 띄운 글 · 파일에 없는 곡선이나 표를 쓰는 재질
  P 세트의 글자 · _COLLECT · 보간 구속의 세트 · 출력 요청(남기는 것 · 뺀 것 · 없는 번호)
  Z 둘째 벌의 ID 줄 — `_ID` 카드의 제목이 &로 시작해도 글이다 · 큰 소리로 멈추는 것을 먼저 말하기(음수 곡선 번호 · 층마다의 각 · 보 요소 식 · 빠진 번호만 든 세트)
  Z3 세트의 멤버 — 번호 칸의 글 · 덱에 없는 절점 · 파트 · 요소 · 세그먼트의 절점
  Z4 점용접(*CONSTRAINED_SPOTWELD → 힘으로 끊어지는 강체) · 일반 용접의 빈 칸 · 입자만 있는 덱
  Z5 점용접 절점을 가리키는 카드 — 구속 · 강제 운동 · 초기 속도 · 파트를 고른 중력이 용접(강체) 때문에 사라지지 않는다
  Z6 강체 벽과 강체 · 점용접 · 묶는 접촉의 절점 — starter 가 벽에서 뺀다. LS-DYNA 와 달라지는 벽만 그렇게 말한다
  Z8 둘째 벌의 제목이 숫자 하나인 ID 줄 — 카드로 읽지 않는다 · 가를 수 없는 줄은 말한다
  Z7 초기 속도 — 절점마다 적은 속도를 세트의 속도가 덮지 않는다 · 뒤 세트에 준 0 이 먹는다

usage: test_export_openradioss.py <KooRemapper 바이너리>
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True

FAILS = []
OKS = []


def check(name, cond, detail=""):
    print("  %-90s %s" % (name, "OK" if cond else "FAIL"))
    (OKS if cond else FAILS).append(name if cond else "%s   %s" % (name, str(detail).strip()[-600:]))
    return cond


def f10(*v):
    return "".join("%10s" % (x if isinstance(x, str) else ("%g" % x if isinstance(x, float) else x)) for x in v)


def node(i, x, y, z, *bc):
    return "%8d%16.7e%16.7e%16.7e" % (i, x, y, z) + "".join("%8d" % b for b in bc)


def el(*v):
    return "".join("%8d" % x for x in v)


CUBE = [(0, 0, 0), (1, 0, 0), (1, 1, 0), (0, 1, 0), (0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]
NODES = [node(i + 1, *c) for i, c in enumerate(CUBE)]
SOLID = ["*ELEMENT_SOLID", el(1, 1, *range(1, 9))]
PART = ["*PART", "block", f10(1, 1, 1)]
SEC = ["*SECTION_SOLID", f10(1, 1)]
MAT = ["*MAT_ELASTIC", f10(1, "7.85E-09", "2.10E+05", 0.3)]
END = ["*CONTROL_TERMINATION", f10(1.0)]
BASE = ["*NODE"] + NODES + SOLID + PART + SEC + MAT + END


class Out:
    """낸 .k 를 블록으로 되읽는다(주석 뺌)."""

    def __init__(self, path):
        self.raw = open(path, encoding="utf-8", errors="replace").read()
        self.blocks = []
        for l in self.raw.split("\n"):
            if l.startswith("$"):
                continue
            if l.startswith("*"):
                self.blocks.append((l.split()[0].upper(), []))
            elif self.blocks:
                self.blocks[-1][1].append(l)
        while self.blocks and self.blocks[-1][1] and self.blocks[-1][1][-1] == "":
            self.blocks[-1][1].pop()

    def of(self, kw):
        return [b for k, b in self.blocks if k == kw]

    def keys(self):
        return [k for k, _ in self.blocks]


def cells(l, w=10):
    return [l[i:i + w].strip() for i in range(0, len(l), w)]


def whole(x):
    """정수 칸 — 수가 아니면(남은 &변수) 글자 그대로"""
    return int(x) if x.lstrip("-").isdigit() else x


class Run:
    def __init__(self, binary, root):
        self.binary, self.root, self.n = binary, root, 0

    def __call__(self, cards, head="*KEYWORD", **opt):
        self.n += 1
        d = os.path.join(self.root, "c%03d" % self.n)
        os.makedirs(d)
        with open(os.path.join(d, "m.k"), "w") as f:
            f.write("\n".join([head] + cards + ["*END", ""]))
        with open(os.path.join(d, "e.yaml"), "w") as f:
            f.write("model: m.k\ntarget: openradioss\noutput: x.k\nreport: x.json\n" + "".join("%s: %s\n" % kv for kv in opt.items()))
        p = subprocess.run([self.binary, "export_solver", "e.yaml"], cwd=d, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.log = p.stdout.decode("utf-8", "replace")
        x = os.path.join(d, "x.k")
        self.rep = json.load(open(os.path.join(d, "x.json"), encoding="utf-8")) if os.path.exists(os.path.join(d, "x.json")) else {}
        return p.returncode, Out(x) if os.path.exists(x) else None, self.rep

    def cls(self, kw, i=0):
        c = [c for c in self.rep["cards"] if c["keyword"] == kw]
        return c[i]["class"] if len(c) > i else None

    def why(self, kw, i=0):
        c = [c for c in self.rep["cards"] if c["keyword"] == kw]
        return " / ".join(c[i]["why"]) if len(c) > i else ""


def curves(o):
    """LCID → LS-DYNA 가 보는 점(배율 · 옮김을 건 것)."""
    out = {}
    for b in o.of("*DEFINE_CURVE"):
        h = cells(b[0]) + [""] * 8
        num = lambda s, d: float(s) if s and float(s) != 0 else d
        sfa, sfo = num(h[2], 1.0), num(h[3], 1.0)
        offa, offo = float(h[4] or 0), float(h[5] or 0)
        out[whole(h[0])] = [(sfa * (float(l[:20]) + offa), sfo * (float(l[20:40]) + offo)) for l in b[1:]]
    return out


def sets(o, kw):
    out = {}
    for b in o.of(kw + "_TITLE") + o.of(kw):
        rows = b[1:] if b and not b[0].strip().isdigit() and not cells(b[0])[0].isdigit() else b
        out[whole((cells(rows[0]) if rows else [""])[0])] = {whole(x) for l in rows[1:] for x in cells(l) if x and x != "0"}
    return out


def mesh(run):
    print("A 메시")
    wide = ["*NODE"] + ["%8d%20.6f%20.6f%20.6f" % ((i + 1,) + c) for i, c in enumerate(CUBE)]
    rc, o, _ = run(wide + SOLID + PART + SEC + MAT + END)
    got = [(int(l[:8]), float(l[8:24]), float(l[24:40]), float(l[40:56])) for l in o.of("*NODE")[0]]
    check("20 칸으로 적은 절점 줄을 표준 칸으로 다시 적는다", got == [(i + 1,) + tuple(map(float, c)) for i, c in enumerate(CUBE)], got)
    many = ["%10d%16.7e%16.7e%16.7e" % ((100 * (i + 1),) + c) for i, c in enumerate(CUBE)]
    rc, o, _ = run(["*NODE"] + many + ["*ELEMENT_SOLID", f10(1, 1, *[100 * k for k in range(1, 9)])] + PART + SEC + MAT + END)
    check("10 칸 번호의 절점 · 요소 줄(세 자리 번호가 칸을 넘는다)을 표준 칸으로",
          [int(l[:8]) for l in o.of("*NODE")[0]] == [100 * k for k in range(1, 9)] and o.of("*ELEMENT_SOLID")[0] == [el(1, 1, *[100 * k for k in range(1, 9)])], o.of("*NODE")[0][:2])
    rc, o, _ = run(wide + SOLID + PART + SEC + MAT + END)
    check("다시 적은 절점은 근사로 말한다", run.cls("*NODE") == "approx" and "표준 칸" in run.why("*NODE"), run.why("*NODE"))
    rc, o, _ = run(BASE)
    check("칸이 맞는 절점 줄은 글자 그대로 둔다", o.of("*NODE")[0] == NODES and run.cls("*NODE") == "exact")
    glued = ["%8d%16.9E%16.9E%16.9E%8d%8d" % (i + 1, -c[0] - 1.0 / 3, -c[1] - 2.0 / 3, -c[2] - .1, 1, 0) for i, c in enumerate(CUBE)]
    rc, o, _ = run(["*NODE"] + glued + SOLID + PART + SEC + MAT + END)
    check("칸이 꽉 차 붙은 절점 줄(%s…)은 글자 그대로 둔다" % glued[0][:18], o.of("*NODE")[0] == glued, o.of("*NODE")[0][:2])
    big = ["%8d%16.7e%16.7e%16.7e" % ((12345671 + i,) + c) for i, c in enumerate(CUBE)]
    rc, o, _ = run(["*NODE"] + big + ["*ELEMENT_SOLID", el(12345678, 1, *range(12345671, 12345679))] + PART + SEC + MAT + END)
    check("붙어 쓴 여덟 자리 번호의 요소 줄은 글자 그대로 둔다", o.of("*ELEMENT_SOLID")[0] == [el(12345678, 1, *range(12345671, 12345679))])
    rc, o, _ = run(["*NODE"] + [node(1, 9, 9, 9)] + NODES + SOLID + PART + SEC + MAT + END)
    check("두 번 적은 절점은 뒤의 것만 남는다", o.of("*NODE")[0] == NODES, o.of("*NODE")[0][:3])
    c4 = [(0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1)]
    mid = lambda a, b: tuple((c4[a][k] + c4[b][k]) / 2 for k in range(3))
    t10 = [node(i + 1, *c) for i, c in enumerate(c4 + [mid(*e) for e in ((0, 1), (1, 2), (2, 0), (0, 3), (1, 3), (2, 3))])]
    for name, n8 in (("1-4 · 2-4 · 3-4", (8, 9, 10)), ("2-4 · 3-4 · 1-4", (9, 10, 8))):
        rc, o, _ = run(["*NODE"] + t10 + ["*ELEMENT_SOLID", el(1, 1), el(1, 2, 3, 4, 5, 6, 7, *n8)] + PART + ["*SECTION_SOLID", f10(1, 16)] + MAT + END)
        check("10 절점 사면체(덱의 N8 ~ N10 이 변 %s) — starter 가 읽는 차례 2-4 · 3-4 · 1-4 로" % name,
              o.of("*ELEMENT_SOLID")[0] == [el(1, 1), el(1, 2, 3, 4, 5, 6, 7, 9, 10, 8)], o.of("*ELEMENT_SOLID"))
        right = n8 == (9, 10, 8)
        check("  LS-DYNA 의 차례(Vol_I 그림 19-31)%s" % ("면 그대로라고 말한다" if right else "가 아니면 덱이 틀렸다고 말한다"),
              run.cls("*ELEMENT_SOLID") == ("exact" if right else "approx") and ("그림 19-31" in run.why("*ELEMENT_SOLID")) == (not right), run.why("*ELEMENT_SOLID"))
    sh = ["*SECTION_SHELL", f10(2, 2, 0.8333, 3), f10(0.5, 0.5, 0.5, 0.5)]
    plate = ["*PART", "plate", f10(2, 2, 1)] + sh
    rc, o, _ = run(BASE + plate + ["*ELEMENT_SHELL", f10(11, 2, 1, 2, 3, 4)])
    line = (o.of("*ELEMENT_SHELL") or [[""]])[0][0] if o else ""
    check("10 칸으로 적은 셸 줄을 8 칸으로 다시 적는다(그대로면 starter 가 요소를 버린다)", line == el(11, 2, 1, 2, 3, 4), line)
    for name, n, want in (("n4 = n1", (1, 2, 3, 1), {(1, 2, 3)}), ("n1 = n2", (1, 1, 2, 3), {(1, 2, 3)}), ("n2 = n3", (1, 2, 2, 3), {(1, 2, 3)})):
        rc, o, _ = run(BASE + plate + ["*ELEMENT_SHELL", el(11, 2, *n)])
        q = [int(x) for x in o.of("*ELEMENT_SHELL")[0][0].split()][2:]
        cyc = {tuple(q[k:3] + q[:k]) for k in range(3)}
        check("삼각 셸 %s — 겹친 절점이 셋째 · 넷째로 오고 감김이 같다" % name, q[2] == q[3] and cyc & want, q)
    rc, o, _ = run(BASE + plate + ["*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 3)])
    check("셋째 · 넷째가 같은 삼각 셸은 그대로다", o.of("*ELEMENT_SHELL")[0][0] == el(11, 2, 1, 2, 3, 3))
    mids = [node(21, .5, 0, 0), node(22, 1, .5, 0), node(23, .5, .5, 0)]
    tri6 = ["*PART", "t6", f10(2, 2, 1), "*SECTION_SHELL", f10(2, 24, 0.8333, 3), f10(0.5, 0.5, 0.5, 0.5)]
    rc, o, _ = run(["*NODE"] + mids + BASE + tri6 + ["*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 3, 21, 22, 23)])
    q = o.of("*ELEMENT_SHELL")[0][0].split()
    check("6 절점 셸은 세 꼭짓점 셸로 내려 적는다(그대로면 앞 네 절점의 사각형이 된다)", q == ["11", "2", "1", "2", "3", "3"], q)
    rc, o, _ = run(["*NODE"] + mids + BASE + tri6 + ["*ELEMENT_SHELL", el(10, 2, 5, 6, 7, 8), el(11, 2, 1, 2, 3, 3, 21, 22, 23, 23), el(12, 2, 5, 6, 7, 7)])
    q = [l.split() for l in o.of("*ELEMENT_SHELL")[0]]
    check("선형 셸과 섞인 블록의 6 절점 셸도 그 줄만 내려 적는다(그대로면 rc 0 으로 질량이 반이 된다)",
          q == ["10 2 5 6 7 8".split(), "11 2 1 2 3 3".split(), "12 2 5 6 7 7".split()] and run.cls("*ELEMENT_SHELL") == "approx", q)
    check("내려 적은 2차 셸은 근사로 말한다", run.cls("*ELEMENT_SHELL") == "approx" and "2차" in run.why("*ELEMENT_SHELL"), run.why("*ELEMENT_SHELL"))
    rc, o, _ = run(BASE + ["*ELEMENT_SOLID_H20", el(31, 1), el(*range(1, 9))])      # 둘째 연결 줄이 없는 20 절점 육면체
    check("꼭짓점으로 못 내리는 *ELEMENT_SOLID_H20 은 빼고 말한다(남기면 파일째 거절)", "*ELEMENT_SOLID_H20" not in o.keys() and run.cls("*ELEMENT_SOLID_H20") == "dropped", o.keys())
    held = [node(i + 1, *c, *((7, 0) if i < 4 else (3, 4) if i == 4 else (0, 7) if i == 5 else (0, 0))) for i, c in enumerate(CUBE)]
    rc, o, _ = run(["*NODE"] + held + SOLID + PART + SEC + MAT + END)
    ns, spc = sets(o, "*SET_NODE_LIST"), {}
    for b in o.of("*BOUNDARY_SPC_SET"):
        for l in b:
            c = cells(l)
            spc[tuple(int(x) for x in c[2:8])] = ns[int(c[0])]
    check("절점 카드의 TC · RC 가 SPC 세트가 된다", spc == {(1, 1, 1, 0, 0, 0): {1, 2, 3, 4}, (0, 0, 1, 1, 1, 0): {5}, (0, 0, 0, 1, 1, 1): {6}}, spc)
    check("  옮긴 구속을 「옮기지 않았다」 고 말하지 않는다", run.cls("*NODE") == "exact" and "않았다" not in run.why("*NODE"), run.why("*NODE"))
    for opt, card, want in (("BETA", "%16.4f" * 5 % (.5, .5, .5, .5, 30.0), "exact"), ("MCID", "%16.4f" * 4 % (.5, .5, .5, .5) + "%16d" % 3, "approx"), ("OFFSET", "%16.4f" % .1, "approx")):
        kw = "*ELEMENT_SHELL_" + opt
        rc, o, _ = run(BASE + plate + [kw, el(11, 2, 1, 2, 3, 4), card])
        w = run.why(kw)
        check("%s — 메시만 옮기는 대상의 말이 붙지 않고 제 규칙이 말한다(%s)" % (kw, want), run.cls(kw) == want and "옮기지 않았다" not in w and o.of(kw) == [[el(11, 2, 1, 2, 3, 4), card]], w)
    rc, o, _ = run(["*NODE"] + NODES + ["", ""] + SOLID + [""] + PART + SEC + MAT + END)
    check("블록 끝의 빈 줄을 뗀다(starter 는 0 인 카드로 읽는다)", len(o.of("*NODE")[0]) == 8 and len(o.of("*ELEMENT_SOLID")[0]) == 1, o.of("*NODE")[0][-2:])


def curve(run):
    print("B 곡선")
    top = ["*SET_NODE_LIST", f10(5), f10(5, 6, 7, 8)]
    pulse = ["*DEFINE_CURVE", f10(3, 0, 1.0, 2.0, 0.1, 0.0), "%20g%20g" % (0, 0), "%20g%20g" % (.1, 5), "%20g%20g" % (.2, 0)]
    rc, o, _ = run(BASE + top + pulse + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    used = lambda o, kw, col: curves(o).get(whole(cells(first(o, kw)[0])[col]), [(9, 9)] * 4)      # 카드가 가리키는 곡선
    p = used(o, "*LOAD_NODE_SET", 2)
    check("해석보다 먼저 끝나는 하중 곡선 뒤에 0 이 이어진다", len(p) == 7 and p[-2][1] == 0 and p[-1][1] == 0 and p[-1][0] >= 1.0 and all(a[0] < b[0] for a, b in zip(p, p[1:])), p)
    check("덱의 점은 그대로다", [tuple(round(v, 12) for v in q) for q in p[2:5]] == [(.1, 0), (.2, 10), (.3, 0)], p)
    check("★0 초보다 늦게(OFFA) 시작하는 하중 곡선 앞에 0 이 이어진다", p[0] == (0, 0) and p[1][1] == 0 and 0 < .1 - p[1][0] < 1e-5, p)
    check("★덱의 곡선에는 0 을 잇지 않고(배율만 점에 셈해 넣는다) 새 곡선을 하중에 물린다", [tuple(round(v, 12) for v in q) for q in curves(o)[3]] == [(.1, 0), (.2, 10), (.3, 0)] and run.cls("*DEFINE_CURVE") == "exact" and "새 곡선" in run.why("*LOAD_NODE_SET"), (o.of("*DEFINE_CURVE")[0], run.why("*LOAD_NODE_SET")))
    rc, o, _ = run(BASE + top + ["*DEFINE_CURVE_TITLE", "late", f10(3), "%20g%20g" % (.4, 4), "%20g%20g" % (2, 4)] + ["*LOAD_BODY_Z", f10(3, 1.0)])
    p = used(o, "*LOAD_BODY_Z", 0)
    check("★첫 가로값이 늦고 해석 끝까지 가는 곡선 — 앞에만 0 을 잇는다", len(p) == 4 and p[0] == (0, 0) and p[1][1] == 0 and 0 < .4 - p[1][0] < 1e-5 and p[2:] == [(.4, 4), (2, 4)], p)
    rc, o, _ = run(BASE + top + ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 4), "%20g%20g" % (.2, 4)] + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    p = used(o, "*LOAD_NODE_SET", 2)
    check("끝 값이 0 이 아니어도 곧바로 0 으로 떨어진다(LS-DYNA 규칙)", p[1] == (.2, 4) and p[2][1] == 0 and 0 < p[2][0] - .2 < 1e-5, p)
    full = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 1), "%20g%20g" % (1, 1)]
    rc, o, _ = run(BASE + top + full + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    check("해석 끝까지 가는 곡선은 그대로 둔다", len(curves(o)[3]) == 2, curves(o))
    rc, o, _ = run(BASE + top + ["*DEFINE_CURVE", f10(3, 0, -0.1, 2.0), "%20g%20g" % (-2, 3), "%20g%20g" % (-1, 4)] + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    p = used(o, "*LOAD_NODE_SET", 2)
    check("★음수 SFA 로 거꾸로 적은 하중 곡선 — 새 곡선의 가로축도 늘어나는 차례다(그대로면 오류 156)", all(a[0] < b[0] for a, b in zip(p, p[1:])) and [tuple(round(v, 12) for v in q) for q in p[2:4]] == [(.1, 8), (.2, 6)], p)
    hard = ["*DEFINE_CURVE", f10(4), "%20g%20g" % (0, 300), "%20g%20g" % (.5, 400)]
    mat24 = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(1, "7.85E-09", "2.10E+05", 0.3), f10(0.0, 0.0, 4), f10(0.0), f10(0.0)]
    rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + SEC + mat24 + END + hard)
    check("재질 곡선에는 0 을 잇지 않는다", curves(o)[4] == [(0, 300), (.5, 400)], curves(o))
    for name, pts in (("먼저 끝나는", ((0, 300), (.5, 400))), ("늦게 시작하는", ((.1, 300), (2, 400)))):
        both = ["*DEFINE_CURVE", f10(4)] + ["%20g%20g" % q for q in pts]
        rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + SEC + mat24 + END + both + top + ["*LOAD_NODE_SET", f10(5, 3, 4, 1.0)])
        p = used(o, "*LOAD_NODE_SET", 2)
        check("★%s 곡선을 재질과 하중이 같이 써도 재질의 곡선은 그대로다(하중만 새 곡선)" % name, curves(o)[4] == list(pts) and cells(o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY")[0][1])[2] == "4" and (p[0] if pts[0][0] else p[-1])[1] == 0 and set(pts) < set(p), (curves(o), o.of("*LOAD_NODE_SET")))
    rc, o, _ = run(BASE + top + pulse + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0), f10(5, 2, 3, 1.0), "*LOAD_NODE_POINT", f10(6, 1, 3, 1.0)])
    check("같은 곡선을 쓰는 하중 셋은 새 곡선 하나를 같이 쓴다", len(curves(o)) == 2 and {cells(l)[2] for k in ("*LOAD_NODE_SET", "*LOAD_NODE_POINT") for l in o.of(k)[0]} == {str(max(curves(o)))}, (list(curves(o)), o.of("*LOAD_NODE_SET")))
    rc, o, _ = run(BASE + top + ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 1), "%20s%20s" % (.5, "&nope")] + UNSOLVED + ["*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    check("점을 읽지 못한 곡선의 하중은 확인하지 못했다고 말한다", run.cls("*LOAD_NODE_SET") == "approx" and "확인하지 못했다" in run.why("*LOAD_NODE_SET") and cells(o.of("*LOAD_NODE_SET")[0][0])[2] == "3", run.why("*LOAD_NODE_SET"))
    ramp = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (2, 8)]
    rc, o, _ = run(BASE + top + ramp + ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(5, 3, 2, 3, 1.0, 0, 0.0, 0.25)])
    c, m = curves(o), cells(o.of("*BOUNDARY_PRESCRIBED_MOTION_SET")[0][0])
    new = int(m[3])
    check("BIRTH 가 있으면 그만큼 민 새 곡선을 물린다", new != 3 and c[new][:2] == [(.25, 0), (2.25, 8)] and c[3] == [(0, 0), (2, 8)], (m, c))
    check("BIRTH 칸과 나머지 칸은 남는다", float(m[7]) == .25 and m[:3] == ["5", "3", "2"], m)
    late = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (.5, 1), "%20g%20g" % (2, 8)]
    rc, o, _ = run(BASE + top + late + ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(5, 3, 2, 3, 1.0, 0, 0.0, 0.25)])
    p = curves(o)[int(cells(o.of("*BOUNDARY_PRESCRIBED_MOTION_SET")[0][0])[3])]
    check("늦게 시작하는 곡선을 BIRTH 만큼 밀 때도 켜진 뒤 첫 점까지 0 이다", p[0] == (.25, 0) and p[1][1] == 0 and 0 < .75 - p[1][0] < 1e-5 and p[2:4] == [(.75, 1), (2.25, 8)], p)


def scales(run):
    """재질이 쓰는 곡선의 배율 — 005 · 063 · 224 · S08 처럼 starter 가 곡선을 다시 짓는 재질은 SFA · SFO · OFFA · OFFO 를 잊는다."""
    print("B2 곡선의 배율")
    bare = ["*NODE"] + NODES + SOLID + PART + SEC + END
    num = lambda l, w=10: [float(x) if x else 0.0 for x in (cells(l, w) + [""] * 8)[:8]]
    pts = lambda b: [tuple(num(l, 20)[:2]) for l in b[1:]]
    F, foam = "*MAT_CRUSHABLE_FOAM", f10(1, "5.0E-11", 30.0, 0.0, 5, 1.0, 0.1)
    for name, head, given, want in (("SFO", (5, 0, 0.0, 2.0), ((0, 1), (0.5, 9)), [(0, 2), (0.5, 18)]), ("SFA", (5, 0, 0.01), ((0, 1), (50, 9)), [(0, 1), (0.5, 9)]), ("OFFA · OFFO", (5, 0, 2.0, 3.0, 0.5, 1.0), ((-0.5, 1), (0, 9)), [(0, 6), (1, 30)]), ("OFFO 만", (5, 0, 0.0, 0.0, 0.0, 1.0), ((0, 1), (0.5, 9)), [(0, 2), (0.5, 10)]),
                                    ("음수 SFA — 차례도 뒤집는다", (5, 0, -1.0, 2.0), ((-0.5, 9), (0, 1)), [(0, 2), (0.5, 18)])):
        rc, o, _ = run(bare + ["*DEFINE_CURVE", f10(*head)] + ["%20g%20g" % q for q in given] + [F, foam])
        b = o.of("*DEFINE_CURVE")[0]
        check("★배율을 점에 셈해 넣는다 — %s" % name, pts(b) == want and num(b[0])[:6] == [5, 0, 1, 1, 0, 0] and run.cls("*DEFINE_CURVE") == "exact" and "셈해 넣" in run.why("*DEFINE_CURVE"), (b, run.why("*DEFINE_CURVE")))
    plain = [f10(5), "%20g%20g" % (0, 1), "%20g%20g" % (0.5, 9)]
    rc, o, _ = run(bare + ["*DEFINE_CURVE"] + plain + [F, foam])
    check("배율이 없는 곡선은 글자 그대로", o.of("*DEFINE_CURVE") == [plain] and "셈해 넣" not in run.why("*DEFINE_CURVE"), o.of("*DEFINE_CURVE"))
    odd = [f10(5, 0, 0.0, 2.0), "%20g%20g" % (0, 1), "%20g%20s" % (0.5, "abc")]
    rc, o, _ = run(bare + ["*DEFINE_CURVE"] + odd + [F, foam])
    check("읽지 못한 점이 있는 곡선은 건드리지 않고 그렇게 말한다", o.of("*DEFINE_CURVE") == [odd] and run.cls("*DEFINE_CURVE") == "approx" and "셈해 넣지 못했다" in run.why("*DEFINE_CURVE"), (o.of("*DEFINE_CURVE"), run.why("*DEFINE_CURVE")))
    rc, o, rep = run(bare + ["*DEFINE_CURVE", f10(5, 0, 0.0, 2.0)] + plain[1:] + ["*DEFINE_CURVE", f10(5, 0, 0.0, 3.0)] + plain[1:] + [F, foam])
    check("겹쳐 뺀 곡선은 고쳤다고 말하지 않는다", len(o.of("*DEFINE_CURVE")) == 1 and sum("배율" in x for x in rep["target_detail"]["rewrites"]) == 1, rep["target_detail"]["rewrites"])
    rc, o, _ = run(bare + ["*DEFINE_CURVE", f10(5, 0, 0.0, 2.0), "%20g%20g" % (0, 1), "%20g%20g" % (0.5, 9), "", "", F, foam])
    check("끝의 빈 줄을 점으로 적지 않는다", pts(o.of("*DEFINE_CURVE")[0]) == [(0, 2), (0.5, 18)], o.of("*DEFINE_CURVE"))
    rc, o, _ = run(bare + ["*DEFINE_CURVE_TITLE", "yield, scaled", "5,0,,2.0", "0,1", "0.5,9", F, foam])
    b = o.of("*DEFINE_CURVE_TITLE")[0]
    check("★제목이 있고 쉼표로 적은 곡선도", b[0] == "yield, scaled" and num(b[1])[:4] == [5, 0, 1, 1] and pts(b[1:]) == [(0, 2), (0.5, 18)], b)
    rc, o, _ = run(longer(bare + ["*DEFINE_CURVE", f10(5, 0, 0.0, 2.0), "%20g%20g" % (0, 1), "%20g%20g" % (0.5, 9), F, foam]), head="*KEYWORD LONG=Y")
    b = o.of("*DEFINE_CURVE")[0]
    check("★LONG 덱에서도", num(b[0], 20)[:6] == [5, 0, 1, 1, 0, 0] and pts(b) == [(0, 2), (0.5, 18)], b)
    soil = ["*MAT_SOIL_AND_FOAM", f10(1, "1.0E-09", 10.0, 20.0, 1.0, 0.1, 0.01, -1.0), f10(0.0, 0, 5)]
    for name, sfa, given, ok in (("음수 SFA 로 압축을 음수로 적은", -1.0, ((0, 0), (0.1, 5), (0.5, 50)), True), ("음수 SFA 로 양수가 된", -1.0, ((-0.5, 50), (-0.1, 5), (0, 0)), False), ("OFFA 로 음수가 된", 1.0, ((0, 9), (1, 0)), True)):
        rc, o, rep = run(bare + ["*DEFINE_CURVE", f10(5, 0, sfa, 1.0, -1.0 if sfa > 0 else 0.0)] + ["%20g%20g" % q for q in given] + soil)
        check("★005 의 부피 변형률 — %s 곡선은 %s" % (name, "받는다" if ok else "받지 않는다"), (rc == 3 and all(x <= 0 for x, _ in pts(o.of("*DEFINE_CURVE")[0]))) if ok else (rc == 1 and "부피 변형률" in rep["error"]), (rc, rep.get("error"), o and o.of("*DEFINE_CURVE")))


def rigid(run):
    print("C 강체 절점이 섞인 세트")
    more = ["*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(2, 1, *range(101, 109))]
    cn = ["*SET_NODE_LIST", f10(20), f10(1, 2, 3, 4), "*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, 20)]
    mix = ["*SET_NODE_LIST", f10(21), f10(1, 2, 101, 102, 103)]
    for kw, tail in (("*BOUNDARY_SPC_SET", (0, 1, 1, 1, 0, 0, 0)), ("*BOUNDARY_PRESCRIBED_MOTION_SET", (3, 2, 3, 1.0, 0, 0.0, 0.0))):
        cv = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (2, 8)]
        rc, o, _ = run(BASE + more + cn + mix + cv + [kw, f10(21, *tail)])
        ns = sets(o, "*SET_NODE_LIST")
        rows = [cells(l) for b in o.of(kw) for l in b]
        got = sorted(sorted(ns[int(r[0])]) for r in rows)
        spc = kw == "*BOUNDARY_SPC_SET"
        # starter 로 잰 것(2026-12-23) — 강체 절점의 일부만 담은 세트의 구속은 사라지고(전부면 맞다), 절점 세트에 건 강제 운동은 강체를 움직이지 못한다(_RIGID 만 된다)
        check("★%s — 연성 절점의 카드%s" % (kw, "와 강체의 절점 전체에 건 카드로 가른다" if spc else "만 남기고 강체 몫은 _RIGID 로"), got == ([[1, 2, 3, 4]] if spc else []) + [[101, 102, 103]], got)
        check("%s — 나머지 칸이 원래와 같다" % kw, all(r[1:] == cells(f10(21, *tail))[1:] for r in rows), rows)
        check("%s — 근사로 센다" % kw, run.cls(kw) == "approx" and "강체" in run.why(kw), run.why(kw))
        if not spc:
            check("강제 운동의 강체 몫 — 그 강체(PID 90)의 _RIGID 가 같은 방향 · 곡선 · 배율이다", [cells(l)[:5] for b in o.of("*BOUNDARY_PRESCRIBED_MOTION_RIGID") for l in b] == [["90", "3", "2", "3", "1"]], o.of("*BOUNDARY_PRESCRIBED_MOTION_RIGID"))
    rc, o, _ = run(BASE + more + cn + ["*SET_NODE_LIST", f10(22), f10(101, 102), "*BOUNDARY_SPC_SET", f10(22, 0, 1, 1, 1, 0, 0, 0)])
    check("섞이지 않은 세트는 그대로다", cells(o.of("*BOUNDARY_SPC_SET")[0][0])[0] == "22" and len(sets(o, "*SET_NODE_LIST")) == 2)
    # LONG — 원본에서 베낀 줄을 또 넓히면 첫 칸만 남는다
    L = lambda *v: "".join("%20s" % x for x in v)
    N = lambda i, x, y, z: "%20d%20.7e%20.7e%20.7e" % (i, x, y, z)
    wide = ["*NODE"] + [N(i + k, c[0] + 5 * (k > 9), c[1], c[2]) for k in (1, 101) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", L(1, 1, *range(1, 9)), L(2, 1, *range(101, 109)),
            "*PART", "block", L(1, 1, 1), "*SECTION_SOLID", L(1, 1), "*MAT_ELASTIC", L(1, 7.85e-9, 2.1e5, 0.3), "*CONTROL_TERMINATION", L(1.0),
            "*SET_NODE_LIST", L(20), L(1, 2, 3, 4), "*CONSTRAINED_NODAL_RIGID_BODY", L(90, 0, 20), "*SET_NODE_LIST", L(21), L(1, 2, 101, 102, 103), "*BOUNDARY_SPC_SET", L(21, 0, 1, 1, 1, 0, 0, 0)]
    rc, o, _ = run(wide, head="*KEYWORD LONG=Y")
    rows = [cells(l, 20)[:8] for b in o.of("*BOUNDARY_SPC_SET") for l in b]
    check("★LONG 덱에서 갈라 낸 강체 몫의 칸이 살아 있다", len(rows) == 2 and all(r[1:] == ["0", "1", "1", "1", "0", "0", "0"] for r in rows), rows)
    # 절점 카드의 구속 칸(TC/RC)도 강체와 연성으로 가른다
    fixed = ["*NODE"] + [node(1, *CUBE[0], 7, 7)] + NODES[1:] + ["*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2], *((7, 7) if i < 2 else ())) for i, c in enumerate(CUBE)]
    rc, o, _ = run(fixed + SOLID + [el(2, 1, *range(101, 109))] + PART + SEC + MAT + END + cn)
    ns = {k: v for kw in ("*SET_NODE_LIST",) for k, v in sets(o, kw).items()}
    rows = [cells(l) for b in o.of("*BOUNDARY_SPC_SET") for l in b]
    check("★*NODE 의 TC · RC — 연성 절점의 구속과 강체 전체의 구속으로 가른다", sorted(sorted(ns[int(r[0])]) for r in rows) == [[1, 2, 3, 4], [101, 102]] and all(r[1:8] == ["0"] + ["1"] * 6 for r in rows), (rows, ns))
    # BIRTH 로 민 곡선이 가르기에서 살아남는다
    ramp = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (2, 8)]
    rc, o, _ = run(BASE + more + cn + mix + ramp + ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(21, 3, 2, 3, 1.0, 0, 0.0, 0.25)])
    used = [int(cells(l)[3]) for kw in ("*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESCRIBED_MOTION_RIGID") for b in o.of(kw) for l in b]
    check("★가른 두 카드가 모두 BIRTH 만큼 민 곡선을 쓴다", len(used) == 2 and all(curves(o)[c][:2] == [(.25, 0), (2.25, 8)] for c in used), (used, curves(o)))
    # 합친 강체 · 강체 절점 하나에 건 운동
    rig = ["*PART", "r1", f10(2, 1, 2), "*PART", "r2", f10(3, 1, 2), "*MAT_RIGID", f10(2, "7.85E-09", "2.10E+05", 0.3), f10(0.0), f10(0.0), "*NODE"] + \
          [node(i + k, c[0] + k / 10, c[1], c[2]) for k in (101, 201) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(2, 2, *range(101, 109)), el(3, 3, *range(201, 209)), "*CONSTRAINED_RIGID_BODIES", f10(2, 3)]
    rc, o, _ = run(BASE + rig + ["*SET_NODE_LIST", f10(31), f10(201, 202), "*BOUNDARY_SPC_SET", f10(31, 0, 0, 0, 1)])
    ns, r = sets(o, "*SET_NODE_LIST"), [cells(l) for b in o.of("*BOUNDARY_SPC_SET") for l in b]
    check("★합쳐진 강체의 절점에 건 구속은 합친 강체 전체에 건다", len(r) == 1 and ns[int(r[0][0])] == set(range(101, 109)) | set(range(201, 209)) and r[0][1:5] == ["0", "0", "0", "1"], (r, ns))
    rc, o, _ = run(BASE + rig + ["*SET_NODE_LIST", f10(31), f10(201, 202)] + ramp + ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(31, 3, 2, 3, 1.0)])
    check("★합쳐진 강체의 절점에 건 운동은 주 강체(PID 2)의 _RIGID 다", "*BOUNDARY_PRESCRIBED_MOTION_SET" not in o.keys() and [cells(l)[:4] for l in o.of("*BOUNDARY_PRESCRIBED_MOTION_RIGID")[0]] == [["2", "3", "2", "3"]], o.keys())
    # CMO ±2 — starter 는 ±1 만 본다
    for cmo, c1, c2, want, cls in ((2.0, 7, 7, "1.0", "approx"), (2.0, 4, 0, "1.0", "dropped"), (-2.0, 7, "111111", "-1.0", "approx")):
        m = ["*PART", "r1", f10(2, 1, 2), "*MAT_RIGID", f10(2, "7.85E-09", "2.10E+05", 0.3), f10(cmo, c1, c2), f10(0.0)] + more[:-1] + [el(2, 2, *range(101, 109))]
        rc, o, _ = run(BASE + m)
        r = cells(o.of("*MAT_RIGID")[0][1])
        check("★*MAT_RIGID CMO %g · CON %s %s — ±1 로 적고 %s" % (cmo, c1, c2, cls), [float(r[0])] + r[1:3] == [float(want), str(c1), str(c2)] and run.cls("*MAT_RIGID") == cls, (r, run.why("*MAT_RIGID")))


def contact(run):
    print("D 접촉")
    c3 = [f10(1, 1, 3, 3), f10(0.2, 0.1, 0.0, 0.0, 20.0, 1), f10(1.0, 1.0)]
    for old, new in (("*CONTACT_SINGLE_SURFACE_ID", "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID"),
                     ("*CONTACT_SURFACE_TO_SURFACE_ID", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_ID"),
                     ("*CONTACT_FORMING_ONE_WAY_SURFACE_TO_SURFACE_ID", "*CONTACT_AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE_ID")):
        rc, o, _ = run(BASE + [old, "         7name"] + c3)
        check("%s 를 받는 이름으로" % old, o.of(new) == [["         7name"] + c3] and run.cls(old) == "approx", (o.keys(), o.of(new)))
        check("%s — 바꾼 이름의 읽지 않는 칸도 말한다(VDC 20)" % old, "VDC 20" in run.why(old), run.why(old))
    wall = ["*ELEMENT_SOLID", el(2, 9, *range(1, 9)), "*PART", "wall", f10(9, 1, 9), "*MAT_ELASTIC", f10(9, "2.7E+03", "7.0E+10", 0.3)]     # 단위가 다른(SI) 바닥
    soft = lambda *a, kw="*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", w=wall: (run(BASE + w + [kw] + c3 + list(a))[1].of(kw) or [[]])[0][3:]
    check("터무니없이 단단한 바닥 — 선택 카드가 없는 벌점 접촉에 SOFT 1 카드를 붙인다(그대로면 닿자마자 발산)", soft() == [f10(1)] and "재질 9" in run.why("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"), soft())
    rubber = ["*ELEMENT_SOLID", el(2, 9, *range(1, 9)), "*PART", "soft", f10(9, 1, 9), "*MAT_ELASTIC", f10(9, "1.2E-09", 2.2, 0.49)]
    check("부드러운 재질은 터무니없는 것이 아니다 — 그대로 두고 강성 규칙을 말한다", soft(w=rubber) == [] and "평균" in run.why("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"), soft(w=rubber))
    a2 = f10(2, 0.1, 0, 1.025, 2, 5, 100, 1)
    check("SOFT 2 → 1 — 나머지 칸과 다음 카드는 그대로", [cells(l) for l in soft(a2, f10(0.0, 1))] == [["1"] + cells(a2)[1:], cells(f10(0.0, 1))], soft(a2, f10(0.0, 1)))
    check("SOFT 1 은 글자 그대로이고 고쳤다고 말하지 않는다", soft(f10(1, 0.2)) == [f10(1, 0.2)] and run.rep["target_detail"]["rewrites"] == [], run.rep["target_detail"])
    check("묶음에는 붙이지 않는다", soft(kw="*CONTACT_TIED_SURFACE_TO_SURFACE") == [])
    er = "*CONTACT_ERODING_SINGLE_SURFACE"
    check("넷째 카드가 있는 접촉은 그 뒤에 붙인다", soft(f10(1, 1, 1), kw=er) == [f10(1, 1, 1), f10(1)], soft(f10(1, 1, 1), kw=er))
    rc, o, _ = run(BASE + wall + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", c3[0], c3[1], ""])
    b = o.of("*CONTACT_AUTOMATIC_SINGLE_SURFACE")[0]
    check("셋째 카드가 빈 줄이어도 그 뒤에 붙인다", len(b) == 4 and not b[2].strip() and b[3] == f10(1), b)
    rc, o, _ = run(BASE + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE"] + c3)
    w = run.why("*CONTACT_AUTOMATIC_SINGLE_SURFACE")
    check("starter 가 읽지 않는 칸을 값과 함께 말한다(VDC 20 · PENCHK 1)", "VDC 20" in w and "PENCHK 1" in w and "VC" not in w.replace("VDC", ""), w)
    rc, o, _ = run(BASE + ["*CONTACT_TIED_SURFACE_TO_SURFACE_THERMAL_ID", "         8t"] + c3 + [f10(9.0, 0.0, 5.0), f10(1)])
    b = o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_ID")
    check("열전달 카드와 _THERMAL 을 떼고 선택 카드는 남긴다", b == [["         8t"] + c3 + [f10(1)]], (o.keys(), b))
    # 깨지는 접착 → 깨지지 않는 묶음(사용자 결정 2026-12-22)
    tail = [f10(6, 1.0, 1.0, 0.5), f10(2, 0.1)]
    for old, new, idl in (("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK_ID", "TIED_SURFACE_TO_SURFACE_OFFSET_ID", ["         4glue"]), ("AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE_TIEBREAK", "TIED_SURFACE_TO_SURFACE_OFFSET", []),
                          ("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK_MORTAR_ID", "TIED_SURFACE_TO_SURFACE_OFFSET_ID", ["         4glue"]), ("TIEBREAK_NODES_TO_SURFACE", "TIED_NODES_TO_SURFACE_OFFSET", []),
                          ("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK_USER_MPP_ID", "TIED_SURFACE_TO_SURFACE_OFFSET_MPP_ID", ["         4glue", f10(0, 200)])):
        rc, o, _ = run(BASE + wall + ["*CONTACT_" + old] + idl + c3 + tail)
        w = run.why("*CONTACT_" + old)
        check("★*CONTACT_%s → 묶음 — 카드 셋만 남고 근사 · 「깨지지 않는다」" % old, o.of("*CONTACT_" + new) == [idl + c3] and run.cls("*CONTACT_" + old) == "approx" and "깨지지 않는다" in w and
              not [k for k in o.keys() if "TIEBREAK" in k], (o.keys(), o.of("*CONTACT_" + new), w))
    rc, o, _ = run(BASE + ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK_THERMAL_ID", "         4glue"] + c3 + tail[:1] + [f10(9.0, 0.0, 5.0), f10(1)])
    check("열전달이 붙은 TIEBREAK 도 카드 셋만 남은 묶음이다", o.of("*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET_ID") == [["         4glue"] + c3] and not [k for k in o.keys() if "TIEBREAK" in k or "THERMAL" in k], o.keys())
    # 두께의 부호와 묶는 거리 — 두 면을 묶는 꼴은 SFSAT·SAST + SFSBT·SBST 가 음수면 starter 가 닿은 뒤에 묶는 TYPE10 으로 읽어 발산한다(엔진으로 재 봄, 2026-12-28). LS-DYNA 는 두께를 적으면 그 배율을 쓰지 않으므로(Vol_I 11-34)
    # 0 으로 적어 TYPE2 로 읽히게 하고, 묶는 거리는 강성 배율로 0.6 배(11-124 주석 4)에 맞춘다. 절점 · 셸 모서리를 묶는 꼴은 늘 TYPE2 라 그대로 둔다
    FACE, NODE_, EDGE = "TIED_SURFACE_TO_SURFACE_OFFSET", "TIED_NODES_TO_SURFACE_OFFSET", "TIED_SHELL_EDGE_TO_SURFACE_BEAM_OFFSET"
    TB = "AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK"
    for old, th, want, reach in ((FACE, (1, 1, -.1, -.2, 1, 1), (1.2, 1.2, -.1, -.2, 0, 0), "0.18"), (FACE, (1, 1, .1, -.3, 1, 1), (1.2, 1.2, .1, -.3, 0, 0), "0.12"), (FACE, (1, 1, .1, -.3, "", 1), (1.2, 1.2, .1, -.3, 0, 0), "0.12"),
                                 (FACE + "_MPP", (1, 1, -.1, -.2, 1, 1), (1.2, 1.2, -.1, -.2, 0, 0), "0.18"), ("TIED_SURFACE_TO_SURFACE", (1, 1, -.1, 0, 1), (1.2, 1.2, -.1, 0, 0, 0), "0.06"), (FACE, (3, 3, -.1, -.2, .5, 2), (1.2, 1.2, -.1, -.2, 0, 0), "0.18"),
                                 (TB, (1, 1, -.1, -.2, 1, 1), (1.2, 1.2, -.1, -.2, 0, 0), ""), ("TIEBREAK_SURFACE_TO_SURFACE", (1, 1, -.1, -.2, 1, 1), (1.2, 1.2, -.1, -.2, 0, 0), ""), (TB, (1, 1, -.1, -.2), (1.2, 1.2, -.1, -.2, 0, 0), ""),
                                 (FACE, (1, 1, -.1, -.2), (1.2, 1.2, -.1, -.2, 0, 0), "0.18"), (FACE, (1, 1, .1, .2, 1, 1), (1.2, 1.2, .1, .2, 1, 1), "0.18"), (FACE, (1, 1, -.1, .3, 1, 1), (1.2, 1.2, -.1, .3, 1, 1), "0.12"),
                                 (FACE, (3, 3, .1, .2, 1, 1), None, "0.45"), (FACE, ("", "", .1, .2), None, "5 %"), (FACE, (1, 1), None, "5 %"), (NODE_, (1, 1, -.1, -.2, 1, 1), None, "0.18"), (EDGE, (1, 1, -.1, -.2, 1, 1), None, "0.18"),
                                 (EDGE, (3, 3, .1, .2, 1, 1), None, "0.18"), (NODE_, (1, 1, -.1, .3, 1, 1), None, "5 %"), ("SPOTWELD", (1, 1, .1, .2, 1, 1), None, "5 %")):
        kw = "*CONTACT_" + old
        rc, o, _ = run(BASE + wall + [kw] + ([f10(0, 200)] if "MPP" in old else []) + c3[:2] + [f10(*th)] + (tail[:1] if "TIEBREAK" in old else []))
        w, tied = run.why(kw), [x for k in o.keys() if "CONTACT" in k for x in o.of(k)]
        card = [float(x or 0) for x in (cells(tied[0][-1]) + [""] * 6)[:6]] if len(tied) == 1 else []
        said = [x for x in run.rep["target_detail"]["rewrites"] if x.startswith(kw + " 의 ")]
        check("★%s 두께 %s — %s · 묶는 거리 %s" % (kw, " ".join(str(x) or "-" for x in th), "처음부터 묶이는 꼴로 고치고 말한다" if want else "그대로 두고 고쳤다고 말하지 않는다", reach or "는 말하지 않는다"),
              card == [float(x or 0) for x in (want or tuple(th) + (0,) * (6 - len(th)))] and len(said) == bool(want) and run.cls(kw) == "approx" and "처음부터 묶이지 않는다" not in w and
              (not reach or ("셈한 " + reach + " 이고" if reach[0] == "0" else reach) in w), (card, said, w))
    # 이름 — starter 가 거절하던 _FAILURE · SHELL_EDGE_TO_SOLID(오류 100210)는 받는 이름으로, 받는데도 뺐던 SPOTWELD 는 그대로(2026-12-28 — starter 와 engine 으로 재 봄)
    for tailname, idl, more in (("", [], []), ("_ID", ["         4glue"], []), ("_MPP", [f10(0, 200)], []), ("_OFFSET", [], []), ("_THERMAL_ID", ["         4glue"], [f10(9.0, 0.0, 5.0)])):
        kw = "*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE" + tailname
        out = "*CONTACT_TIED_SURFACE_TO_SURFACE" + tailname.replace("_THERMAL", "")
        rc, o, _ = run(BASE + wall + [kw] + idl + c3 + more)
        check("★%s → 받는 이름의 묶음 — 깨지는 응력(FS · FD)을 잃었다고 말한다" % kw, o.of(out) == [idl + c3] and not [k for k in o.keys() if "FAILURE" in k] and run.cls(kw) == "dropped" and
              "깨지는 응력(FS 0.2 · FD 0.1)" in run.why(kw) and "깨지지 않는 묶음" in run.why(kw), (o.keys(), run.cls(kw), run.why(kw)))
    rc, o, _ = run(BASE + wall + ["*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE", c3[0], f10(0, 0), c3[2]])
    check("… FS · FD 가 비면 잃은 것이 없다(근사)", run.cls("*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE") == "approx", run.why("*CONTACT_TIED_SURFACE_TO_SURFACE_FAILURE"))
    for old, new in (("TIED_SHELL_EDGE_TO_SOLID", "TIED_SHELL_EDGE_TO_SURFACE"), ("TIED_SHELL_EDGE_TO_SOLID_ID", "TIED_SHELL_EDGE_TO_SURFACE_ID"), ("SPOTWELD", "SPOTWELD"), ("SPOTWELD_ID", "SPOTWELD_ID"), ("SPOTWELD_WITH_TORSION", "SPOTWELD_WITH_TORSION"),
                     ("SPOTWELD_CONSTRAINED_OFFSET", "SPOTWELD_CONSTRAINED_OFFSET")):
        idl = ["         4glue"] if old.endswith("_ID") else []
        rc, o, _ = run(BASE + wall + ["*CONTACT_" + old] + idl + c3)
        check("★*CONTACT_%s — 묶음으로 남는다(근사)" % old, o.of("*CONTACT_" + new) == [idl + c3] and run.cls("*CONTACT_" + old) == "approx" and "/INTER/TYPE2" in run.why("*CONTACT_" + old), (o.keys(), run.cls("*CONTACT_" + old), run.why("*CONTACT_" + old)))
    for one in ("AUTOMATIC_SINGLE_SURFACE", "AUTOMATIC_GENERAL"):         # 두 쪽이 한 칸에 적힌 꼴 — SURFB 가 빈 묶음에서는 starter 가 멈춘다(오류 1725)
        rc, o, _ = run(BASE + ["*CONTACT_" + one + "_TIEBREAK_ID", "         4glue"] + c3 + tail)
        w = run.why("*CONTACT_" + one + "_TIEBREAK_ID")
        check("★*CONTACT_%s_TIEBREAK → 보통 접촉 — 못 옮김이고 넷째 카드만 뗀다(선택 카드는 남는다)" % one, o.of("*CONTACT_" + one + "_ID") == [["         4glue"] + c3 + tail[1:]] and
              run.cls("*CONTACT_" + one + "_TIEBREAK_ID") == "dropped" and "접착이 사라지고" in w and not [k for k in o.keys() if "TIE" in k], (o.keys(), o.of("*CONTACT_" + one + "_ID"), w))
    rc, o, _ = run(BASE + wall + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE_TIEBREAK"] + c3 + tail[:1])
    check("… 그 접촉에도 단단한 바닥이면 SOFT 1 을 적는다", o.of("*CONTACT_AUTOMATIC_SINGLE_SURFACE") == [c3 + [f10(1)]], o.of("*CONTACT_AUTOMATIC_SINGLE_SURFACE"))
    rc, o, _ = run(BASE + ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK"] + c3[:2])
    check("필수 카드가 모자란 TIEBREAK 는 덱 결함으로 말하고 뺀다", run.cls("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK") == "dropped" and "덱 결함" in run.why("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK") and
          not [k for k in o.keys() if "CONTACT" in k], o.keys())
    kw = "*CONSTRAINED_TIED_NODES_FAILURE"
    rc, o, _ = run(BASE + ["*SET_NODE_LIST", f10(5), f10(1, 2), kw, "$ nsid", f10(5, 0.085, 1)])
    check("★%s → *CONSTRAINED_NODE_SET DOF 7 · 근사 · 「깨지지 않는다」" % kw, [[float(x) for x in cells(l)[:3]] for l in o.of("*CONSTRAINED_NODE_SET")[0]] == [[5, 7, 0]] and run.cls(kw) == "approx" and
          "깨지지 않는다" in run.why(kw) and kw not in o.keys(), (o.of("*CONSTRAINED_NODE_SET"), run.why(kw)))
    rc, o, _ = run(BASE + ["*SET_NODE_LIST", f10(5), f10(1, 2), kw, f10(5, 0.085, 1), f10(6, 0.085, 1)])
    check("한 키워드에 묶음 여럿을 적은 카드는 덱 결함 — 첫 줄만 옮긴다", len(o.of("*CONSTRAINED_NODE_SET")[0]) == 1 and run.cls(kw) == "dropped" and "덱 결함" in run.why(kw), (o.of("*CONSTRAINED_NODE_SET"), run.why(kw)))
    rc, o, _ = run(BASE + [kw, f10(55, 0.085, 1)])
    check("세트가 덱에 없는 묶음은 덱 결함으로 말하고 뺀다", "*CONSTRAINED_NODE_SET" not in o.keys() and run.cls(kw) == "dropped" and "덱 결함" in run.why(kw), run.why(kw))
    rc, o, _ = run(BASE + ["*CONTACT_ADD_WEAR", f10(1)])
    check("모르는 접촉 이름은 뺀다", "*CONTACT_ADD_WEAR" not in o.keys() and run.cls("*CONTACT_ADD_WEAR") == "dropped")


def parts(run):
    print("E 섹션 · 재질 · 파트")
    for ef, want in ((-1, "2"), (-2, "2"), (1, "1"), (13, "13")):
        rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + ["*SECTION_SOLID", f10(1, ef)] + MAT + END)
        check("솔리드 ELFORM %d → %s" % (ef, want), cells(o.of("*SECTION_SOLID")[0][0])[1] == want and ("압력 평균이 없는" in run.why("*SECTION_SOLID")) == (ef == 13))
    sh = lambda ef: ["*PART", "p2", f10(2, 2, 1), "*SECTION_SHELL", f10(2, ef, 1.0, 3), f10(0.5, 0.6, 0.5, 0.5, 1.0), "*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 4)]
    rc, o, _ = run(BASE + sh(16))
    w = run.why("*SECTION_SHELL")
    check("셸 ELFORM 16 → -16(완전 적분을 지킨다)", cells(o.of("*SECTION_SHELL")[0][0])[1] == "-16", o.of("*SECTION_SHELL"))
    check("셸 — 전단 계수 · 다른 두께 · NLOC 를 말한다", "5/6" in w and "T1" in w and "NLOC 1" in w, w)
    null = ["*MAT_NULL", f10(2, "1.0E-09"), "*EOS_LINEAR_POLYNOMIAL", f10(4, 0.0, 2000.0), f10(0.0, 1.0)]
    eos = ["*PART", "fluid", f10(1, 1, 2, 4), "*PART", "steel", f10(2, 1, 1, 4), "*PART", "skin", f10(3, 3, 2, 4), "*SECTION_SHELL", f10(3, 2), f10(0.5),
           "*ELEMENT_SOLID", el(2, 2, *range(1, 9)), "*ELEMENT_SHELL", el(11, 3, 1, 2, 3, 4)]
    rc, o, _ = run(["*NODE"] + NODES + SOLID + eos + SEC + MAT + null + END)
    got = {cells(b[1])[0]: (cells(b[1]) + [""] * 4)[3] for b in o.of("*PART")}
    check("EOSID 는 상태식을 쓰는 솔리드(널 재질)에만 남는다", got == {"1": "4", "2": "0", "3": "0"}, got)
    rc, o, rep = run(BASE + ["*PART", "empty", f10(9, 9, 9)])
    check("요소도 재질도 없는 파트는 뺀다", rc == 3 and [cells(b[1])[0] for b in o.of("*PART")] == ["1"], o.of("*PART"))
    rc, o, rep = run(["*NODE"] + NODES + SOLID)
    check("*PART 카드가 없는 메시 — 파일은 쓰되 rc 3 과 파트 번호로 말한다", rc == 3 and rep["target_detail"]["parts_without_material"] == [1] and run.cls("*ELEMENT_SOLID") == "dropped", rep.get("target_detail"))
    lc = ["*DEFINE_CURVE", f10(9)] + ["%20g%20g" % q for q in ((-.5, -900), (-.2, -120), (0, 0), (.2, 80), (.5, 150))]
    gi = [f10(.05, 3000.0), f10(.1, 300.0)]
    foam = lambda km, pr, visco, name="*MAT_SIMPLIFIED_RUBBER/FOAM": [name, f10(1, "1.1E-09", km), f10(1.0, 1.0, 1.0, 9, 0.0, 0.0, 0.0, pr), f10(0, 0.0, 0.0, 0.0, visco)] + gi
    for name, m, said, left in (("KM 이 작은 고무", foam(10.0, 0.0, 1.0), "KM", 2), ("KM 이 큰 고무", foam(3000.0, 0.0, 1.0), None, 2), ("폼(PR 0.2)", foam(10.0, 0.2, 1.0), "PR", 2),
                                ("PR 0.495 인 고무", foam(3000.0, 0.495, 1.0), None, 2), ("VISCO 0", foam(3000.0, 0.0, 0.0), "Gi", 0), ("숫자 이름 · VISCO 0", foam(3000.0, 0.0, 0.0, "*MAT_181"), "Gi", 0)):
        rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + SEC + m + END + lc)
        w = run.why(m[0])
        got = {k for k, t in (("KM", "경고 3109"), ("PR", "PR 0.2"), ("Gi", "쓰이지 않는 Gi")) if t in w}
        check("★181 %s — %s" % (name, said or "말할 것이 없다"), got == ({said} if said else set()) and o.of("*MAT_SIMPLIFIED_RUBBER/FOAM")[0][3:] == zeros(gi[:left]), (w, o.of("*MAT_SIMPLIFIED_RUBBER/FOAM")))
    for hr in (3.0, 2.0):
        rc, o, _ = run(["*NODE"] + NODES + ["*ELEMENT_SHELL", el(11, 1, 1, 2, 3, 4), "*PART", "sheet", f10(1, 1, 1), "*SECTION_SHELL", f10(1, 2), f10(0.5)] +
                       ["*MAT_HILL_3R", f10(1, "2.8900E-6", 70.0, .333, hr), f10(.699, .776, .775, 9), f10(2.0), f10("", "", "", 1.0), f10(0.0)] + END + lc)
        w = run.why("*MAT_HILL_3R")
        check("122 셸(HR %g) — 굽힘 강성이 사라진다고 못 옮김으로 말하고 카드는 둔다" % hr, run.cls("*MAT_HILL_3R") == "dropped" and "굽힘 강성" in w and ("HR 2" in w) == (hr == 2) and "*MAT_HILL_3R" in o.keys(), w)
    rc, o, rep = run(BASE + ["*MAT_ADD_THERMAL_EXPANSION", f10(1, 0, "1.2E-05")])
    c = cells(o.of("*MAT_ADD_THERMAL_EXPANSION")[0][0])
    check("상수 팽창 계수에 값이 1 인 곡선을 물린다", int(c[1]) in curves(o) and {y for _, y in curves(o)[int(c[1])]} == {1.0} and float(c[2]) == 1.2e-5, c)


def laminate(run):
    print("F 적층 셸 · 변수로 적은 파트 · 초기 응력")
    row = lambda *v: "".join("%10s" % x for x in v)
    ply = [row(1, .1, 0.0, "", 2, .2, 45.0, ""), row(2, .3, 0.0)]
    comp = lambda *more: ["*PART_COMPOSITE", "lam", f10(7, 2, 0.0, 0.0, 0.0, 0, 0, 0), *ply, *more, "*ELEMENT_SHELL", el(11, 7, 1, 2, 3, 4)]
    m2 = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(2, "2.7E-09", "7.0E+04", 0.33, 200.0), f10(0.0), f10(0.0), f10(0.0)]
    rc, o, rep = run(BASE + comp() + m2)
    got = o.of("*PART_COMPOSITE")[0]
    mats = {cells(b[0])[0]: cells(b[0]) for b in o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY")}
    c = cells(got[2])
    check("층 카드의 빈 칸이 0 이 된다(빈 채면 그 뒤의 층이 rc 0 으로 사라진다)", [x for x in c[1:4] + c[5:8]] == ["0.1", "0.0", "0", "0.2", "45.0", "0"] and cells(got[3])[:4] == ["2", "0.3", "0.0", "0"], got)
    copy = mats.get(c[0], [""] * 5)
    check("탄성 층은 같은 상수 · 항복 1e20 의 탄소성 사본을 쓴다", c[0] not in ("1", "2") and [float(x or 0) for x in copy[1:5]] == [7.85e-9, 2.1e5, .3, 1e20] and c[4] == "2", (c, mats))
    check("다른 파트가 쓰는 탄성 재질은 그대로 있다", cells(o.of("*MAT_ELASTIC")[0][0])[0] == "1" and cells(o.of("*PART")[0][1])[2] == "1")
    rc, o, rep = run(BASE + comp(row(55, .1, 0.0)) + m2)
    check("덱에 없는 층 재질을 말한다", rep["target_detail"]["parts_without_material"] == [7] and "재질 55" in run.why("*PART_COMPOSITE") and run.cls("*PART_COMPOSITE") == "dropped", rep["target_detail"])
    rc, o, rep = run(BASE + comp(row(56, .1, 0.0)) + m2 + ["*MAT_ORIENTED_CRACK", f10(56, "7.85E-09", "2.10E+05", 0.3)])
    c = cells(o.of("*PART_COMPOSITE")[0][-1])
    copy = {cells(b[0])[0]: cells(b[0]) for b in o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY")}[c[0]]
    check("못 받는 층 재질도 그 카드의 값으로 만든 탄소성 사본이 된다", rc == 3 and c[0] != "56" and [float(x) for x in copy[1:5]] == [7.85e-9, 2.1e5, .3, 1e20] and run.cls("*MAT_ORIENTED_CRACK") == "dropped", (c, copy))

    def inc(name, pid):
        path = os.path.join(run.root, name)
        with open(path, "w") as f:
            f.write("\n".join(["*KEYWORD", "*PARAMETER_LOCAL", f10("Iid", pid, "Imid", 1), "*PART", "iga", f10("&id", "&id", "&mid"), "*END", ""]))
        return ["*INCLUDE", path]

    rc, o, _ = run(BASE + inc("a.k", 5))
    check("번호를 변수로 적은 파트 — 요소도 섹션도 없으면 뺀다(오류 178)", [cells(b[1])[0] for b in o.of("*PART")] == ["1"], o.of("*PART"))
    rc, o, _ = run(BASE + inc("a2.k", 5) + inc("b2.k", 6))
    check("★인클루드마다 다른 값인 지역 변수 — 저마다의 값으로 풀고 정의는 남기지 않는다", run.cls("*PARAMETER_LOCAL", 1) == "exact" and "*PARAMETER_LOCAL" not in o.keys() and "파트 5 " in run.why("*PART", 1) and "파트 6 " in run.why("*PART", 2), [run.why("*PART", i) for i in range(3)])
    rc, o, _ = run(BASE + ["*SECTION_SOLID", f10(6, 1), "*ELEMENT_SOLID", el(2, 6, *range(1, 9))] + inc("a3.k", 5) + inc("b3.k", 6))
    check("지역 변수는 그 파일의 값으로 읽는다 — 요소가 쓰는 파트 6 만 남는다", len(o.of("*PART")) == 2 and "파트 5 " in run.why("*PART", 1) and not run.why("*PART", 2), [run.why("*PART", i) for i in range(3)])
    rc, o, _ = run(BASE + ["*PARAMETER", f10("Iq", 2), "*PART", "used", f10("&q", 1, 1), "*ELEMENT_SOLID", el(2, 2, *range(1, 9))])
    check("요소가 쓰는 파트는 변수로 적었어도 남긴다", len(o.of("*PART")) == 2, o.of("*PART"))
    sh = ["*PART", "p2", f10(2, 2, 1), "*SECTION_SHELL", f10(2, 16, 1.0, 3), f10(0.5), "*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 4)]
    for n, want in ((1, "16"), (4, "-16")):
        rc, o, _ = run(BASE + sh + ["*INITIAL_STRESS_SHELL", f10(11, n, 1)] + [f10(0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)] * n)
        check("셸 초기 응력 NPLANE %d — ELFORM 16 을 %s 로" % (n, want), cells(o.of("*SECTION_SHELL")[0][0])[1] == want, o.of("*SECTION_SHELL"))
    for name, ro, e in (("밀도", 0, 2.1e5), ("탄성 계수", 7.85e-9, 0)):
        rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + SEC + ["*MAT_ELASTIC", f10(1, ro, e, 0.3)] + END)
        check("%s 를 0 으로 둔 탄성 재질을 말한다(오류 683)" % name, run.cls("*MAT_ELASTIC") == "dropped" and "683" in run.why("*MAT_ELASTIC"), run.why("*MAT_ELASTIC"))


def substitutes(run):
    print("I 못 받는 재질 · 유리 · 흐르는 파트(사용자 결정 2026-12-22)")
    rc, o, _ = run(["*NODE"] + NODES + SOLID + PART + SEC + MAT + ["*MAT_ELASTIC", f10(1, "1.0E-09", "1.0E+03", 0.3)] + END)
    check("★같은 MID 를 두 번 정의하면 뒤 카드를 못 옮김으로 말한다 — starter 는 오류 없이 앞 것을 쓴다", run.cls("*MAT_ELASTIC") == "exact" and run.cls("*MAT_ELASTIC", 1) == "dropped" and "두 번 정의" in run.why("*MAT_ELASTIC", 1), run.why("*MAT_ELASTIC", 1))
    base = ["*NODE"] + NODES + SOLID + PART + SEC + END
    crack = ["*MAT_ORIENTED_CRACK_TITLE", "glue", f10(1, "7.85E-09", "2.10E+05", 0.3, 5.0)]
    rc, o, rep = run(base + crack)
    b = o.of("*MAT_ELASTIC_TITLE")
    check("못 받는 재질 → 같은 번호 · 제목 · 밀도 · E · 푸아송비의 탄성 재질", rc == 3 and len(b) == 1 and b[0][0] == "glue" and [float(x) for x in cells(b[0][1])] == [1, 7.85e-9, 2.1e5, .3] and
          not [k for k in o.keys() if "CRACK" in k], (rc, b, o.keys()))
    check("대장은 못 옮김이고 대신 넣은 값을 말한다", run.cls("*MAT_ORIENTED_CRACK_TITLE") == "dropped" and "대신 탄성 재질" in run.why("*MAT_ORIENTED_CRACK_TITLE") and
          rep["target_detail"]["elastic_substitutes"] == [{"mid": 1, "material": "*MAT_ORIENTED_CRACK", "density": 7.85e-9, "young": 2.1e5, "poisson": .3}], rep["target_detail"])
    rc, o, rep = run(base + ["*MAT_017", f10(1, "7.85E-09", "2.10E+05", 0.3)])
    check("숫자 이름의 못 받는 재질도 같다", rc == 3 and len(o.of("*MAT_ELASTIC")) == 1, o and o.keys())
    rc, o, rep = run(base + ["*MAT_024", f10(1, "7.85E-09", "2.10E+05", 0.3, 200.0), f10(0.0), f10(0.0), f10(0.0)])
    check("숫자 이름의 받는 재질은 이름으로 적고 값은 그대로다", rc == 3 and run.cls("*MAT_024") == "approx" and
          o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY") == [zeros([f10(1, "7.85E-09", "2.10E+05", 0.3, 200.0), f10(0.0), f10(0.0), f10(0.0)])] and not o.of("*MAT_ELASTIC"), o and o.keys())
    for name, card in (("E 가 없는 재질", ["*MAT_ANISOTROPIC_ELASTIC", f10(1, "7.85E-09", 1.0, 1.0)]), ("E 가 곡선 번호(음수)", ["*MAT_ORIENTED_CRACK", f10(1, "7.85E-09", -3.0, 0.3)]),
                       ("변수로 적은 E", ["*MAT_ORIENTED_CRACK", f10(1, "7.85E-09", "&ee", 0.3)]), ("변수로 적은 PR", ["*MAT_ORIENTED_CRACK", f10(1, "7.85E-09", 100.0, "&pr")]), ("밀도 0", ["*MAT_ORIENTED_CRACK", f10(1, 0.0, 100.0, 0.3)]), ("푸아송비 0.5", ["*MAT_ORIENTED_CRACK", f10(1, 1.0, 100.0, 0.5)])):
        rc, o, rep = run(base + card)
        check("%s — 값을 읽을 수 없으면 쓰지 않는다(rc 1)" % name, rc == 1 and o is None and "파트 1(*MAT_" in (rep["error"] or ""), rep.get("error"))
    rc, o, rep = run(base + MAT + ["*MAT_ANISOTROPIC_ELASTIC", f10(5, "7.85E-09", 1.0, 1.0)])
    check("아무 요소도 쓰지 않는 못 받는 재질은 뺄 뿐이다", rc == 3 and "*MAT_ANISOTROPIC_ELASTIC" not in o.keys(), rep.get("error"))
    rc, o, rep = run(base + MAT + ["*MAT_ANISOTROPIC_ELASTIC", f10(5, "7.85E-09", 1.0, 1.0), "*PART", "spare", f10(9, 1, 5)])
    check("요소가 없는 파트의 못 읽는 재질은 막지 않는다", rc == 3 and "*MAT_ANISOTROPIC_ELASTIC" not in o.keys(), rep.get("error"))

    # 유리 — 절점이 따로인 육면체 둘. 칸 폭 · 쉼표 · 두 줄 꼴의 덱 글자를 남은 절점으로 고친다
    top = [(i + 9, (x, y, z + 1)) for i, (x, y, z) in enumerate(CUBE)]
    glass = ["*SECTION_SOLID_PERI", f10(1, 48), f10(1.01, 1), "*MAT_ELASTIC_PERI", f10(1, "2.4E-09", "7.2E+04", 1.0, 1e20)]
    more = ["*SET_NODE_LIST", f10(4), f10(*range(1, 9)), f10(*range(9, 17)), "*BOUNDARY_SPC_NODE", f10(10, 0, 1, 1, 1), "*SET_SEGMENT", f10(6), f10(9, 10, 11, 12)] + END
    for name, head, w, rows in (("고정 칸", "*KEYWORD", 8, [el(1, 1, *range(1, 9)), el(2, 1, *range(9, 17))]), ("쉼표", "*KEYWORD", 8, ["1,1,1,2,3,4,5,6,7,8", "2,1, 9,10,11,12,13,14,15,16"]),
                                ("두 줄 꼴", "*KEYWORD", 8, [el(1, 1), el(*range(1, 9)), el(2, 1), el(*range(9, 17))]), ("칸이 어긋난 줄", "*KEYWORD", 8, [el(1, 1, *range(1, 9)), "2 1 9 10 11 12 13 14 15 16"]),
                                ("I10", "*KEYWORD I10=Y", 10, [f10(1, 1, *range(1, 9)), f10(2, 1, *range(9, 17))])):
        nl = [("%" + str(w) + "d%16.7e%16.7e%16.7e") % ((i,) + p) + (("%" + str(w) + "d") * 2 % (7, 0) if i == 9 else "") for i, p in list(enumerate(CUBE, 1)) + top]
        rc, o, rep = run(["*NODE"] + nl + ["*ELEMENT_SOLID"] + rows + PART + glass + more, head=head)
        got = [int(x) for l in o.of("*ELEMENT_SOLID")[0] for x in (l.split(",") if "," in l else cells(l, w)) if x.strip()]
        check("유리 · %s — 요소가 남은 절점을 쓰고 없앤 절점 줄은 빠진다" % name, rc == 3 and got == [1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 2, 1, 5, 6, 7, 8, 13, 14, 15, 16] and
              [int(l[:w]) for l in o.of("*NODE")[0]] == [1, 2, 3, 4, 5, 6, 7, 8, 13, 14, 15, 16], (got, len(o.of("*NODE")[0])))
        s4 = sets(o, "*SET_NODE_LIST")
        check("유리 · %s — 세트 · 구속 · 세그먼트 · 절점 카드의 구속도 남은 절점으로" % name, s4[4] == {1, 2, 3, 4, 5, 6, 7, 8, 13, 14, 15, 16} and [v for k, v in s4.items() if k != 4] == [{5}] and
              cells(o.of("*BOUNDARY_SPC_NODE")[0][0])[0] == "6" and cells(o.of("*SET_SEGMENT")[0][1])[:4] == ["5", "6", "7", "8"], (s4, o.of("*BOUNDARY_SPC_NODE"), o.of("*SET_SEGMENT")))
    m = [float(x) for x in cells(o.of("*MAT_ELASTIC")[0][0])]
    check("유리의 재질은 푸아송비 0.25 의 탄성 · 섹션은 여느 솔리드(ELFORM 1)", m == [1, 2.4e-9, 7.2e4, .25] and [cells(l) for l in o.of("*SECTION_SOLID")[0]] == [["1", "1"]] and
          run.cls("*SECTION_SOLID_PERI") == "dropped" and run.cls("*MAT_ELASTIC_PERI") == "dropped" and "*SECTION_SOLID_PERI" not in o.keys(), (m, o.of("*SECTION_SOLID")))
    rc, o, rep = run(["*NODE"] + [node(i, *p) for i, p in list(enumerate(CUBE, 1)) + top] + ["*ELEMENT_SOLID", el(1, 1, *range(1, 9)), el(2, 1, *range(9, 17))] + PART + glass + ["*BOUNDARY_SPC_NODE_ID", f10(7), f10(10, 0, 1, 1, 1)] + END)
    check("칸을 고칠 자리를 단정하지 못한 카드가 가리키는 절점은 줄을 남기고 말한다", [int(l[:8]) for l in o.of("*NODE")[0]][8] == 10 and len(o.of("*NODE")[0]) == 13 and "고치지 못했다" in run.why("*BOUNDARY_SPC_NODE_ID"),
          (o.of("*NODE"), run.why("*BOUNDARY_SPC_NODE_ID")))

    for title, sec, mid in (("*SECTION_SOLID 의 ELFORM 48", ["*SECTION_SOLID", f10(1, 48)], "1"), ("ELFORM 을 비운 *SECTION_SOLID_PERI", ["*SECTION_SOLID_PERI", f10(1), f10(1.01, 1)], "1")):
        rc, o, rep = run(["*NODE"] + [node(i, *p) for i, p in list(enumerate(CUBE, 1)) + top] + ["*ELEMENT_SOLID", el(1, 1, *range(1, 9)), el(2, 1, *range(9, 17))] + PART + sec + MAT + END)
        check("%s 만으로도 유리다 — 합치고 ELFORM 1 로" % title, len(o.of("*NODE")[0]) == 12 and [cells(l) for l in o.of("*SECTION_SOLID")[0]] == [["1", "1"]] and rep["parts"][0]["kind"] == "glass", (len(o.of("*NODE")[0]), o.of("*SECTION_SOLID")))

    # 흐르는 파트 — 파트 2(ALE)와 파트 3(여느)
    ale = ["*NODE"] + [node(i, *p) for i, p in list(enumerate(CUBE, 1)) + top] + ["*ELEMENT_SOLID", el(1, 3, *range(1, 9)), "$ fluid", el(2, 2, *range(9, 17)), "*PART", "steel", f10(3, 1, 1), "*PART", "air", f10(2, 2, 2, 2)] + SEC + MAT + \
          ["*SECTION_SOLID", f10(2, 11), "*MAT_NULL", f10(2, "1.0E-12"), "*EOS_LINEAR_POLYNOMIAL", f10(2, 0.0, 100.0), f10(0.0, 1.0)] + END
    k = lambda *v: ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(*v), f10(0.0), f10(0.0)]
    extra = ["*SET_PART_LIST", f10(1), f10(2), "*SET_PART_LIST", f10(2), f10(2, 3), "*SET_SEGMENT", f10(3), f10(13, 14, 15, 16), "*SET_NODE_LIST", f10(4), f10(13, 14), "*SET_NODE_LIST", f10(5), f10(1, 13)] + k(3, 1, 3, 2) + k(3, 2, 3, 2) + k(3, 2, 3, 3) + k(3, 3, 3, 0) + k(3, 3, 3, 3) + k(4, 3, 4, 3) + k(5, 3, 4, 3)
    rc, o, rep = run(ale + extra)
    check("흐르는 파트는 *PART · 요소째 빼고 여느 파트는 그대로", rc == 3 and [cells(b[1])[0] for b in o.of("*PART")] == ["3"] and o.of("*ELEMENT_SOLID") == [[el(1, 3, *range(1, 9))]] and
          rep["target_detail"]["parts_left_out"] == [2], (o.of("*PART"), o.of("*ELEMENT_SOLID"), rep["target_detail"]))
    check("한 쪽이 뺀 파트뿐인 접촉(빈 세트 · 파트 · 세그먼트 · 절점 세트)은 뺀다 — 일부 빠진 세트의 접촉은 남긴다", [cells(b[0])[1:4] for b in o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE")] == [["2", "3", "2"], ["3", "3", "3"], ["3", "4", "3"]], o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"))
    check("파트 · 요소 · 접촉에 뺐다고 말한다", run.cls("*PART", 1) == "dropped" and run.cls("*PART") == "exact" and "파트째" in run.why("*ELEMENT_SOLID") and run.cls("*ELEMENT_SOLID") == "dropped" and
          run.cls("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE") == "dropped", run.why("*PART", 1))
    n = [(c["items"], c["written"]) for c in rep["cards"] if c["keyword"] in ("*ELEMENT_SOLID", "*PART")]
    check("★뺀 요소와 파트는 옮긴 수에 들지 않는다", n == [(2, 1), (1, 1), (1, 0)] and "가운데" not in run.why("*ELEMENT_SOLID"), (n, run.why("*ELEMENT_SOLID")))
    rc, o, rep = run([l.replace(f10(2, 11), f10(2, 5)) for l in ale])
    check("1 점 ALE(5)는 재질이 흐르는 것(널 재질)이면 뺀다", rep["target_detail"]["parts_left_out"] == [2], rep["target_detail"])
    rc, o, rep = run([l.replace(f10(2, 11), f10(2, 5)).replace(f10(2, 2, 2, 2), f10(2, 2, 1)) for l in ale])
    check("1 점 ALE(5)를 탄성 재질에 쓴 파트는 남긴다", rep["target_detail"]["parts_left_out"] == [] and len(o.of("*PART")) == 2, rep["target_detail"])
    rc, o, rep = run([l for l in ale if l != el(1, 3, *range(1, 9))])
    check("흐르는 파트뿐이면 쓰지 않는다", rc == 1 and o is None and "흐르는" in (rep["error"] or ""), rep.get("error"))


def viscous(run):
    print("F2 점탄성")
    ve = lambda *terms: ["*MAT_GENERAL_VISCOELASTIC_TITLE", "ve", f10(1, "1.2E-09", 3000.0), f10(0)] + [f10(*t) for t in terms]
    run_ = lambda m: run(["*NODE"] + NODES + SOLID + PART + SEC + m + END)
    rc, o, _ = run_(ve((200.0, 0.0), (100.0, 500.0), (170.0, 50.0)))
    b = o.of("*MAT_HYPERELASTIC_RUBBER_TITLE")
    c, d = (cells(b[0][1]), cells(b[0][2])) if b else ([""] * 8, [""] * 8)
    pr = (3 * 3000 - 2 * 200) / (6 * 3000 + 2 * 200)
    check("전단 이완 재질 → 초탄성(N 0) — 이름 · 밀도 · 푸아송비 · C10 = G∞/2",
          b and b[0][0] == "ve" and c[0] == "1" and float(c[1]) == 1.2e-9 and abs(float(c[2]) - pr) < 1e-7 and c[3] == "0" and float(d[0]) == 100.0, b)
    check("이완 항은 그대로 옮긴다", b and [[float(x) for x in cells(l)] for l in b[0][3:]] == [[100, 500] + [0] * 6, [170, 50] + [0] * 6], b)
    rc, o, _ = run_(ve((100.0, 500.0), (100.0, 50.0)))
    c = cells(o.of("*MAT_HYPERELASTIC_RUBBER_TITLE")[0][2])
    check("장기 항이 없으면 순간 강성의 0.0001 배를 넣고 말한다", float(c[0]) == 0.01 and "0.0001" in run.why("*MAT_GENERAL_VISCOELASTIC_TITLE"), c)
    rc, o, _ = run_(ve((200.0, 0.0), (100.0, 500.0, 50.0, 10.0)))
    check("부피 이완이 있으면 카드를 두고 못 옮김으로 센다", o.of("*MAT_GENERAL_VISCOELASTIC_TITLE") and run.cls("*MAT_GENERAL_VISCOELASTIC_TITLE") == "dropped" and "Ki" in run.why("*MAT_GENERAL_VISCOELASTIC_TITLE"))


def loads(run):
    print("G 하중 · 구속 · 쉼표")
    cv = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 1), "%20g%20g" % (2, 1)]
    sh = ["*PART", "p2", f10(2, 2, 1), "*SECTION_SHELL", f10(2, 2), f10(0.5), "*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 4), el(12, 2, 5, 6, 7, 7)]
    rc, o, _ = run(BASE + sh + cv + ["*SET_SHELL_LIST", f10(6), f10(11, 12), "*LOAD_SHELL_SET", f10(6, 3, 2.5, 0.1)])
    seg = {int(cells(b[0])[0]): [[int(x) for x in cells(l)] for l in b[1:]] for b in o.of("*SET_SEGMENT")}
    r = cells(o.of("*LOAD_SEGMENT_SET")[0][0])
    check("셸 세트 압력 → 세그먼트 세트(감김 그대로)", seg.get(int(r[0])) == [[1, 2, 3, 4], [5, 6, 7, 7]] and [float(x) for x in r[1:]] == [3, 2.5, .1], (seg, r))
    check("원래 *LOAD_SHELL_SET 은 남지 않는다", "*LOAD_SHELL_SET" not in o.keys())
    rc, o, _ = run(BASE + ["*BOUNDARY_SPC_NODE", f10(1, 1, 1, 1, 0, 0, 0)])
    check("좌표계가 없는 SPC 는 빼고 말한다", "*BOUNDARY_SPC_NODE" not in o.keys() and "좌표계 1" in run.why("*BOUNDARY_SPC_NODE") and run.why("*BOUNDARY_SPC_NODE").startswith("덱 결함") and "DOFRZ" in run.why("*BOUNDARY_SPC_NODE") and run.cls("*BOUNDARY_SPC_NODE") == "dropped")
    have = ["*SET_NODE_LIST", f10(5), f10(1, 2, 3, 4), "*SET_SEGMENT", f10(5), f10(1, 2, 3, 4)]
    for kw, tail in (("*LOAD_SEGMENT_SET", (3, 1.0)), ("*LOAD_NODE_SET", (3, 3, 1.0)), ("*BOUNDARY_SPC_SET", (0, 1, 1, 1)), ("*BOUNDARY_PRESCRIBED_MOTION_SET", (3, 2, 3, 1.0))):
        rc, o, _ = run(BASE + have + cv + [kw, f10(77, *tail)])
        check("★%s 의 세트가 덱에 없으면 빼고 말한다" % kw, kw not in o.keys() and run.cls(kw) == "dropped" and "세트 77 이 덱에 없다" in run.why(kw), (run.why(kw), o.of(kw)))
        rc, o, _ = run(BASE + have + cv + [kw, f10(77, *tail), f10(5, *tail)])
        check("%s — 있는 세트의 줄은 남는다" % kw, len(o.of(kw)) == 1 and o.of(kw)[0] == [f10(5, *tail)] and run.cls(kw) == "dropped", o.of(kw))
    mo = lambda sid, dof: [f10(sid, dof, 2, 3, 1.0)] + ([f10(77, 0.0)] if dof == 9 else [])
    # DOF 9 ~ 12 는 starter 가 말없이 버린다(잼 2026-12-23) — 남겨 두고 옮겼다고 하지 않는다
    for title, rows, want in (("DOF 9 의 줄은 둘째 카드까지 뺀다", mo(5, 9) + mo(5, 3), mo(5, 3)), ("없는 세트의 줄은 둘째 카드까지 뺀다", mo(66, 9) + mo(5, 3), mo(5, 3)), ("DOF 12 의 줄을 뺀다", mo(8, 12) + mo(5, 3), mo(5, 3))):
        rc, o, _ = run(BASE + have[:3] + ["*SET_SEGMENT", f10(8), f10(1, 2, 3, 4)] + cv + ["*BOUNDARY_PRESCRIBED_MOTION_SET"] + rows)
        check("강제 운동 세트 — %s" % title, [l for b in o.of("*BOUNDARY_PRESCRIBED_MOTION_SET") for l in b] == want and run.cls("*BOUNDARY_PRESCRIBED_MOTION_SET") == "dropped", o.of("*BOUNDARY_PRESCRIBED_MOTION_SET"))
    two = ["*BOUNDARY_SPC_SET_ID", "         1first", f10(5, 0, 1, 1, 1), "        88second", f10(5, 0, 1, 1, 1)]
    rc, o, _ = run(BASE + have + two)
    check("_ID 가 붙은 블록의 둘째 ID 줄을 세트로 읽지 않는다", o.of(two[0]) == [two[1:]], o.of(two[0]))
    rc, o, _ = run(BASE + cv + ["*PARAMETER", "Isid               5", "*SET_NODE_LIST", "     &sid", f10(1, 2, 3, 4), "*LOAD_NODE_SET", f10(5, 3, 3, 1.0)])
    check("번호가 변수인 세트도 있는 세트다", o.of("*LOAD_NODE_SET") == [[f10(5, 3, 3, 1.0)]] and "덱에 없다" not in run.why("*LOAD_NODE_SET"), run.why("*LOAD_NODE_SET"))
    for dof, fault in ((12456, True), (0, True), (8, False), (7, None)):
        rc, o, _ = run(BASE + ["*SET_NODE_LIST", f10(5), f10(1, 2), "*CONSTRAINED_NODE_SET", f10(5, dof)])
        w = run.why("*CONSTRAINED_NODE_SET")
        check("*CONSTRAINED_NODE_SET DOF %d — %s" % (dof, {True: "매뉴얼에 없는 값은 짐작하지 않고 덱 결함으로 말하며 뺀다", False: "압전 전위는 못 옮긴다", None: "그대로"}[fault]),
              run.cls("*CONSTRAINED_NODE_SET") == ("exact" if fault is None else "dropped") and ("*CONSTRAINED_NODE_SET" in o.keys()) == (fault is None) and ("덱 결함" in w) == bool(fault), (w, o.keys()))
    itp = ["*CONSTRAINED_INTERPOLATION", f10(1, 8, 3), f10(5, 123), f10(6, 123), f10(7, 123)]
    for n, want in ((8, "dropped"), (5, "exact")):
        rc, o, _ = run(BASE + itp + ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (2, 8), "*BOUNDARY_PRESCRIBED_MOTION_NODE", f10(n, 3, 2, 3, 1.0)])
        w = run.why("*BOUNDARY_PRESCRIBED_MOTION_NODE")
        check("보간 구속의 %s 절점에 건 강제 운동 — %s" % ("종속" if n == 8 else "독립", want), run.cls("*BOUNDARY_PRESCRIBED_MOTION_NODE") == want and ("종속 절점" in w) == (n == 8), w)
    rc, o, _ = run(BASE + ["*DEFINE_CURVE", "3,,,1.0", "0.0,1.0", "2.0,", "*DEFINE_CURVE_TITLE", "name, with, comma", f10(4), "0.0,1.0", "2.0,2.0"])
    check("쉼표 사이의 빈 칸을 0 으로", o.of("*DEFINE_CURVE")[0][:2] == ["3,0,0,1.0", "0.0,1.0"], o.of("*DEFINE_CURVE"))
    check("쉼표가 든 제목 줄은 건드리지 않는다", o.of("*DEFINE_CURVE_TITLE")[0][0] == "name, with, comma")


def titled(kw, n):
    """이 카드의 n 째 줄이 제목인가"""
    return n % 2 == 1 if kw == "*PART" else n == 1 and (kw.startswith("*PART_") or kw.endswith("_TITLE"))


def zeros(rows, **give):
    """낸 재질 카드 — 빈 칸은 0 이다(starter 는 빈 칸을 정해지지 않은 값으로 읽기도 한다). give 는 기본값을 적는 칸(r줄c칸)"""
    out = [[x if x not in ("", "0") else give.get("r%dc%d" % (r + 1, c + 1), "0") for c, x in enumerate((cells(l) + [""] * 8)[:8])] for r, l in enumerate(rows)]
    return [f10(*r) for r in out]


def longer(lines):
    """표준 폭 덱의 줄을 LONG=Y 꼴(칸마다 20)로 — *DEFINE_CURVE 의 점은 이미 20 칸이다"""
    out, kw, n = [], "", 0
    for l in lines:
        if l[0] in "*$":
            kw, n = (l, 0) if l[0] == "*" else (kw, n)
            out.append(l)
            continue
        n += 1
        w = [8, 16, 16, 16, 8, 8] if kw == "*NODE" else [8, 8, 16, 8] if kw.startswith("*ELEMENT_SPH") else [8] * 10 if kw.startswith("*ELEMENT_") else [10] * 8
        if titled(kw, n) or (kw.startswith(("*DEFINE_CURVE", "*DEFINE_TABLE")) and n > 1 + kw.endswith("_TITLE")):
            out.append(l)
            continue
        at = [sum(w[:i]) for i in range(len(w))]
        out.append("".join("%20s" % l[a:a + b].strip() for a, b in zip(at, w) if a < len(l)))
    return out


def tenth(lines):
    """요소 · 절점의 여덟 칸을 열 칸으로(I10) — 다른 카드는 표준과 같다"""
    out, kw = [], ""
    for l in lines:
        kw = l if l[0] == "*" else kw
        w = [8, 16, 16, 16, 8, 8] if kw == "*NODE" else [8, 8, 16, 8] if kw.startswith("*ELEMENT_SPH") else [8] * 10 if kw.startswith("*ELEMENT_") else None
        out.append(l if l[0] in "*$" or not w else "".join("%*s" % (max(b, 10), l[sum(w[:i]):sum(w[:i + 1])].strip()) for i, b in enumerate(w) if sum(w[:i]) < len(l)))
    return out


TWO = BASE + ["*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(2, 2, *range(101, 109)), "*PART", "second", f10(2, 1, 1)]
CV = ["*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 1), "%20g%20g" % (2, 1)]
RIGID3 = ["*NODE"] + [node(i + 301, c[0], c[1] + 5, c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(3, 3, *range(301, 309)), "*PART", "rigid", f10(3, 1, 3), "*MAT_RIGID", f10(3, "7.85E-09", "2.10E+05", 0.3), f10(0.0), f10(0.0)]


def first(o, kw):
    """그 이름의 첫 블록 — 없으면 빈 줄 셋(견줄 값이 없어 항이 빨갛게 남는다)"""
    return (o.of(kw) if o else []) and o.of(kw)[0] or [""] * 6


def refs(run):
    """세트와 그것을 가리키는 카드 — 기대값은 OpenRadioss starter 로 잰 것이다(2026-12-23). 없는 세트를 가리키는 초기 속도 · 벽은 말없이 모델 전체에 걸린다."""
    print("J 세트 · 참조")
    vel = lambda sid, styp: ["*INITIAL_VELOCITY_GENERATION", f10(sid, styp, 0.0, 0.0, 0.0, -9.0), f10(0.0)]
    rc, o, _ = run(TWO + ["*SET_PART_LIST_GENERATE", f10(61), f10(2, 5)] + vel(61, 1))
    check("★*SET_PART_LIST_GENERATE — 읽지 못하는 꼴은 푼 목록으로 적는다(빼면 속도가 모델 전체에 걸린다)", sets(o, "*SET_PART_LIST") == {61: {2}} and "*SET_PART_LIST_GENERATE" not in o.keys() and run.cls("*SET_PART_LIST_GENERATE") == "exact" and
          cells(first(o, "*INITIAL_VELOCITY_GENERATION")[0])[:2] == ["61", "1"] and run.cls("*INITIAL_VELOCITY_GENERATION") == "exact", (o.keys(), run.why("*SET_PART_LIST_GENERATE")))
    base = ["*SET_NODE_LIST", f10(11), f10(1, 2), "*SET_NODE_LIST", f10(12), f10(3, 4)]
    for kw, rows in (("*SET_NODE_ADD", [f10(11, 12)]), ("*SET_NODE_COLUMN", [f10(n) for n in (1, 2, 3, 4)]), ("*SET_NODE_GENERAL", ["%-10s" % "NODE" + f10(1, 2, 3, 4)]), ("*SET_NODE_INTERSECT", [f10(11, 11)])):
        cards = [kw, f10(70)] + rows + CV
        for use in (["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(70, 3, 2, 3, 1.0)], ["*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, 70)], ["*RIGIDWALL_PLANAR", f10(70, 0, 0), f10(0.0, 0.0, -1.0, 0.0, 0.0, 1.0, 0.3)]):
            if kw != "*SET_NODE_ADD" and use[0] != "*RIGIDWALL_PLANAR":
                continue
            rc, o, _ = run(TWO + base + cards + use)
            check("★%s — starter 가 읽는 꼴은 그대로 두고 %s 가 그것을 쓴다" % (kw, use[0]), o.of(kw) == [cards[1:2] + rows] and o.of(use[0]) == [use[1:]] and run.cls(kw) == "exact" and run.cls(use[0]) in ("exact", "approx"), (o.of(kw), o.of(use[0]), run.why(kw)))
    seg = ["*SET_SEGMENT_GENERAL", f10(71), "%-10s" % "SEG" + f10(1, 2, 3, 4)]
    rc, o, _ = run(TWO + CV + seg + ["*LOAD_SEGMENT_SET", f10(71, 3, 1.0)])
    check("*SET_SEGMENT_GENERAL — 읽히는 꼴을 못 옮겼다고 말하지 않는다", o.of(seg[0]) == [seg[1:]] and run.cls(seg[0]) == "exact", run.why(seg[0]))
    # 풀지 못한 세트 · 덱에 없는 세트 — 가리키는 카드까지 내린다
    odd = ["*SET_NODE_GENERAL", f10(72), "%-10s" % "VOL" + f10(1)]
    for name, more, sid in (("풀지 못한", odd, 72), ("덱에 없는", [], 77)):
        for use in (vel(sid, 3), ["*INITIAL_VELOCITY", f10(sid), f10(0.0, 0.0, -9.0)], ["*RIGIDWALL_PLANAR", f10(sid, 0, 0), f10(0.0, 0.0, -1.0, 0.0, 0.0, 1.0, 0.3)], ["*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, sid)],
                    ["*CONSTRAINED_EXTRA_NODES_SET", f10(3, sid)]):
            rc, o, _ = run(TWO + RIGID3 + more + use)
            check("★%s 세트 %d 을 가리키는 %s 를 빼고 말한다" % (name, sid, use[0]), use[0] not in o.keys() and run.cls(use[0]) == "dropped" and "세트 %d" % sid in run.why(use[0]) and "*SET_NODE_GENERAL" not in o.keys(), (o.of(use[0]), run.why(use[0])))
    rc, o, _ = run(TWO + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(77, 0, 2), f10(0.1), f10(0.0)])
    check("★덱에 없는 파트 세트의 접촉을 빼고 말한다", "*CONTACT_AUTOMATIC_SINGLE_SURFACE" not in o.keys() and run.cls("*CONTACT_AUTOMATIC_SINGLE_SURFACE") == "dropped", run.why("*CONTACT_AUTOMATIC_SINGLE_SURFACE"))
    # 동적 이완에서만 쓰는 곡선
    for sidr, load, curve_ in ((0, "exact", "exact"), (1, "dropped", "exact"), (2, "exact", "dropped")):
        cv = ["*DEFINE_CURVE", f10(3, sidr), "%20g%20g" % (0, 1), "%20g%20g" % (2, 1)]
        rc, o, _ = run(TWO + base + cv + ["*DEFINE_CURVE", f10(4), "%20g%20g" % (0, 1), "%20g%20g" % (2, 1), "*LOAD_NODE_SET", f10(11, 3, 3, 1.0), f10(12, 3, 4, 1.0)])
        rows = [cells(l)[0] for b in o.of("*LOAD_NODE_SET") for l in b]
        check("★SIDR %d 곡선의 하중 — %s" % (sidr, "본 해석에 걸리지 않으므로 그 줄을 뺀다" if sidr == 1 else "남긴다"), rows == (["12"] if sidr == 1 else ["11", "12"]) and run.cls("*LOAD_NODE_SET") == load and run.cls("*DEFINE_CURVE") == curve_ and
              ("SIDR" in run.why("*LOAD_NODE_SET") + run.why("*DEFINE_CURVE")) == (sidr > 0), (rows, run.why("*LOAD_NODE_SET"), run.why("*DEFINE_CURVE")))
    # 국소 좌표계 · 상자
    ax = ["*DEFINE_COORDINATE_SYSTEM", f10(7, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0), f10(-1.0, 1.0, 0.0), "*DEFINE_BOX", f10(9, -1.0, 4.0, -1.0, 9.0, 0.5, 9.0)]
    rc, o, _ = run(TWO + ax + ["*INITIAL_VELOCITY_NODE", f10(5, 1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 7)])
    r = cells(first(o, "*INITIAL_VELOCITY_NODE")[0]) + [""] * 8
    check("★*INITIAL_VELOCITY_NODE 의 ICID — 전역 성분으로 돌려 적는다", all(abs(float(a) - b) < 1e-6 for a, b in zip(r[1:4], (-.5 ** .5, 1.5 * 2 ** .5, 3.0))) and r[7] in ("", "0"), r)
    for use, at in ((["*RIGIDWALL_PLANAR", f10(0, 0, 9), f10(0.0, 0.0, 30.0, 0.0, 0.0, 0.0, 0.3)], 0), (["*INITIAL_VELOCITY", f10(0, 0, 9), f10(0.0, 0.0, -9.0)], 0)):
        rc, o, _ = run(TWO + ax + use)
        r = cells(first(o, use[0])[0]) + [""] * 4
        check("★%s 의 BOXID — 상자 안 절점의 세트로 적는다(그대로면 모든 절점)" % use[0], sets(o, "*SET_NODE_LIST").get(int(r[at] or 0)) == {5, 6, 7, 8} and r[2] in ("", "0"), (r, sets(o, "*SET_NODE_LIST")))
    run(TWO + ["*RIGIDWALL_PLANAR", f10(0, 0, 0), f10(0.0, 0.0, 30.0, 0.0, 0.0, 0.0, 0.3, 5.0)])
    check("벽의 WVEL 은 읽히지 않는다고 말한다", run.cls("*RIGIDWALL_PLANAR") == "approx" and "WVEL" in run.why("*RIGIDWALL_PLANAR"), run.why("*RIGIDWALL_PLANAR"))
    # starter 가 읽는데 뺐던 이름
    w1, w2 = f10(0, 0, 0), f10(0.0, 0.0, 30.0, 0.0, 0.0, 0.0, 0.3)
    flat = f10(1.0, 0.0, 30.0, 20.0, 30.0)
    segs = ["*SET_SEGMENT", f10(8), f10(1, 2, 3, 4)]
    for want, use in (("exact", ["*RIGIDWALL_PLANAR_MOVING", w1, w2, f10(0.005, 1000.0)]), ("exact", ["*RIGIDWALL_PLANAR_MOVING_ID", f10(4) + "drop weight", w1, w2, f10(0.005, 1000.0)]), ("exact", ["*RIGIDWALL_GEOMETRIC_FLAT", w1, w2, flat]),
                      ("exact", ["*LOAD_SEGMENT", f10(3, 2.5, 0.0, 1, 2, 3, 4)]), ("exact", ["*LOAD_SEGMENT_SET_ID", f10(1) + "press", f10(8, 3, 2.5)]), ("exact", ["*LOAD_BODY_VECTOR", f10(3, 9810.0), f10(0.0, 0.0, 1.0)]),
                      ("exact", ["*ELEMENT_MASS_PART", "%8d%16s%16s%8d" % (1, "0.0025", "0.0", 0)]), ("approx", ["*CONSTRAINED_JOINT_SPHERICAL", f10(5, 101)])):
        rc, o, _ = run(TWO + CV + segs + use)
        check("%s — starter 가 읽는 카드를 남긴다(%s)" % (use[0], want), o.of(use[0]) == [use[1:]] and run.cls(use[0]) == want, (o.of(use[0]), run.why(use[0])))
    rc, o, _ = run(TWO + CV + ["*ELEMENT_MASS_PART", "%8d%16s%16s%8d" % (1, "0.0025", "0.0", 0), "%8d%16s%16s%8d" % (2, "0.0", "0.05", 0)])
    check("★마지막 질량(FINMASS)으로 적은 줄은 뺀다 — starter 는 더하는 질량으로 읽는다", len(first(o, "*ELEMENT_MASS_PART")) == 1 and run.cls("*ELEMENT_MASS_PART") == "dropped" and "FINMASS" in run.why("*ELEMENT_MASS_PART"), o.of("*ELEMENT_MASS_PART"))
    bd = lambda *t: ["*BOUNDARY_SPC_SET_BIRTH_DEATH", f10(11, 0, 1, 1, 1), f10(*t[0]), f10(12, 0, 0, 0, 1), f10(*t[1])]
    for name, times, want, cls in (("늘 켜진 것", ((0.0, 0.0), (0.0, "1.0E+20")), ["11", "12"], "exact"), ("끝 시각 뒤에 꺼지는 것", ((0.0, 5.0), (0.0, 0.0)), ["11", "12"], "exact"), ("도중에 켜지는 것", ((0.2, 0.0), (0.0, 0.0)), ["12"], "dropped"), ("도중에 꺼지는 것", ((0.0, 0.5), (0.0, 0.0)), ["12"], "dropped")):
        rc, o, _ = run(TWO + base + bd(*times))
        rows = [cells(l) for b in o.of("*BOUNDARY_SPC_SET") for l in b]
        check("★*BOUNDARY_SPC_SET_BIRTH_DEATH — %s" % name, [r[0] for r in rows] == want and "*BOUNDARY_SPC_SET_BIRTH_DEATH" not in o.keys() and run.cls("*BOUNDARY_SPC_SET_BIRTH_DEATH") == cls, (rows, run.why("*BOUNDARY_SPC_SET_BIRTH_DEATH")))
    for kw, tail in (("*BOUNDARY_SPC_SET", (0, 1, 1, 1)), ("*BOUNDARY_PRESCRIBED_MOTION_SET", (3, 2, 3, 1.0))):
        rc, o, _ = run(TWO + base + CV + [kw + "_ID", f10(1) + "title", f10(11, *tail), f10(12, *tail)])
        check("★%s_ID — ID 줄 하나에 카드가 둘이면 ID 줄을 뗀다(starter 는 둘째 카드를 말없이 잃는다)" % kw, [cells(l)[0] for b in o.of(kw) for l in b] == ["11", "12"] and kw + "_ID" not in o.keys(), o.of(kw) + o.of(kw + "_ID"))


def forms(run):
    """덱의 글자 꼴 — 20 칸 카드(+) · 쉼표 · LONG · 한 블록에 제목이 여럿"""
    print("K 글자 꼴")
    L = lambda *v: "".join("%20s" % x for x in v)
    rc, o, _ = run(["*NODE"] + NODES + ["*ELEMENT_SOLID+", L(1, 1, *range(1, 9))] + PART + SEC + MAT + END)
    check("★*ELEMENT_SOLID+ — 덱의 폭으로 다시 적는다(그대로면 요소가 말없이 0 개)", o.of("*ELEMENT_SOLID") == [[el(1, 1, *range(1, 9))]] and "*ELEMENT_SOLID+" not in o.keys(), o.keys())
    rc, o, _ = run(["*NODE+"] + ["%20d%20.7e%20.7e%20.7e" % ((i + 1,) + c) for i, c in enumerate(CUBE)] + SOLID + PART + SEC + MAT + END)
    check("★*NODE+ — 절점 여덟의 좌표가 덱의 폭으로 남는다", [[float(l[8 + 16 * k:24 + 16 * k]) for k in range(3)] for l in (o.of("*NODE") or [[]])[0]] == [list(c) for c in CUBE], o.of("*NODE"))
    visc = ["*PART", "gel", f10(2, 1, 5), "*MAT_GENERAL_VISCOELASTIC+", L(5, "1.0E-09", 2000.0), L(0), L(0.2, 100.0), L(0.5, 0.0), "*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(2, 2, *range(101, 109))]
    rc, o, _ = run(BASE + visc)
    r = [cells(l) for l in (o.of("*MAT_HYPERELASTIC_RUBBER") or [[]])[0]]
    check("★*MAT_GENERAL_VISCOELASTIC+ — 바꿔 적은 고무 카드가 덱의 폭이다", len(r) == 3 and r[0][0] == "5" and abs(float(r[1][0]) - .25) < 1e-9 and [float(x) for x in r[2][:2]] == [.2, 100], r)
    shell = ["*PART", "gel", f10(2, 2, 5), "*SECTION_SHELL", f10(2, 2), f10(0.5), "*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 4), "*MAT_GENERAL_VISCOELASTIC", f10(5, "1.0E-09", 2000.0), f10(0), f10(0.2, 100.0), f10(0.5, 0.0)]
    rc, o, _ = run(BASE + shell)
    check("★셸이 쓰는 *MAT_GENERAL_VISCOELASTIC 은 바꾸지 않고 말한다(바꾼 식은 셸을 받지 않아 오류 3046)", "*MAT_GENERAL_VISCOELASTIC" in o.keys() and run.cls("*MAT_GENERAL_VISCOELASTIC") == "dropped" and "셸" in run.why("*MAT_GENERAL_VISCOELASTIC"), run.why("*MAT_GENERAL_VISCOELASTIC"))
    # 쉼표로 적은 세트
    for kw, rows, want in (("*SET_SEGMENT", ["61", "1,2,3,4"], [[61], [1, 2, 3, 4]]), ("*SET_NODE_LIST_GENERATE", ["61", "1,4"], [[61], [1, 4]])):
        rc, o, _ = run(BASE + [kw] + rows)
        check("★쉼표로 적은 %s 를 고정폭으로 적는다" % kw, [[int(x) for x in cells(l) if x and "," not in x] for l in first(o, kw)] == want, o.of(kw))
    # 강제 운동 — LONG · 쉼표의 빈 VID · DEATH
    wide = ["*NODE"] + ["%20d%20.7e%20.7e%20.7e" % ((i + 1,) + c) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", L(1, 1, *range(1, 9)), "*PART", "block", L(1, 1, 1), "*SECTION_SOLID", L(1, 1), "*MAT_ELASTIC", L(1, 7.85e-9, 2.1e5, 0.3),
                        "*CONTROL_TERMINATION", L(1.0), "*DEFINE_CURVE", L(3), L(0, 1), L(2, 1), "*SET_NODE_LIST", L(11), L(1, 2)]
    for kw, who in (("*BOUNDARY_PRESCRIBED_MOTION_SET", 11), ("*BOUNDARY_PRESCRIBED_MOTION_NODE", 5)):
        rc, o, _ = run(wide + [kw, L(who, 3, 2, 3, 1.5)], head="*KEYWORD LONG=Y")
        r = cells(first(o, kw)[0], 20)
        check("★LONG 덱의 %s — 빈 VID · DEATH · BIRTH 를 0 으로 채운다(오류 137)" % kw, r[:4] == [str(who), "3", "2", "3"] and [float(x or 1) for x in r[4:]] == [1.5, 0, 0, 0], r)
        rc, o, _ = run(BASE + CV + ["*SET_NODE_LIST", f10(11), f10(1, 2), kw, "%d,3,2,3,1.5" % who])
        r = cells(first(o, kw)[0])
        check("★쉼표로 적은 %s — 고정폭으로 적고 빈 칸을 0 으로" % kw, r[:4] == [str(who), "3", "2", "3"] and [float(x or 1) for x in r[4:]] == [1.5, 0, 0, 0], r)
    # VID 를 쓰는 강제 운동 — starter 는 20 칸 카드에서 VID 를 읽지 못해 전역 X 로 움직인다(엔진으로 재 봄). 그 카드만 표준 폭으로
    AX = ["*DEFINE_VECTOR", f10(6, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0)]
    for kw, who, ident in (("*BOUNDARY_PRESCRIBED_MOTION_SET", 11, []), ("*BOUNDARY_PRESCRIBED_MOTION_NODE", 5, []), ("*BOUNDARY_PRESCRIBED_MOTION_SET_ID", 11, [77])):
        for form, head, deck, mark in (("LONG=Y", "*KEYWORD LONG=Y", wide + longer(AX), " -"), ("` +`", "*KEYWORD", BASE + CV + ["*SET_NODE_LIST", f10(11), f10(1, 2)] + AX, "")):
            rc, o, _ = run(deck + [kw + ("" if mark else " +")] + [L(i) + "push, slowly" for i in ident] + [L(who, 4, 2, 3, 1.5, 6), L(who, 1, 2, 3, 1.5)][:2 - len(ident)], head=head)
            r = first(o, kw)
            check("★VID 를 쓰는 %s(%s) — 그 카드만 표준 폭으로 적는다" % (kw, form), kw + mark in o.raw.split("\n") and [[float(x or 0) for x in cells(l) + [""] * 8][:8] for l in r[len(ident):]] == [[who, 4, 2, 3, 1.5, 6, 0, 0], [who, 1, 2, 3, 1.5, 0, 0, 0]][:2 - len(ident)]
                  and (not ident or r[0] == f10(77) + "push, slowly") and run.cls(kw) == "exact", (r, run.why(kw)))
    rc, o, _ = run(wide + longer(AX) + ["*BOUNDARY_PRESCRIBED_MOTION_SET", L(11, 4, 2, 3, "1.23456789012345", 6)], head="*KEYWORD LONG=Y")
    check("★표준 폭에 들지 않는 자릿수는 줄였다고 말한다", run.cls("*BOUNDARY_PRESCRIBED_MOTION_SET") == "approx" and "자릿수" in run.why("*BOUNDARY_PRESCRIBED_MOTION_SET"), run.why("*BOUNDARY_PRESCRIBED_MOTION_SET"))
    rc, o, _ = run(wide + longer(AX) + ["*BOUNDARY_PRESCRIBED_MOTION_SET", L(11, 4, 2, 3, 1.5, 6), L("00000000011", 3, 2, 3)], head="*KEYWORD LONG=Y")
    check("★표준 폭에 들지 않는 번호가 있으면 빼고 말한다", "*BOUNDARY_PRESCRIBED_MOTION_SET" not in " ".join(o.keys()) and run.cls("*BOUNDARY_PRESCRIBED_MOTION_SET") == "dropped" and "VID" in run.why("*BOUNDARY_PRESCRIBED_MOTION_SET"), (o.keys(), run.why("*BOUNDARY_PRESCRIBED_MOTION_SET")))
    # 한 블록에 벌이 여럿
    sec = ["*SECTION_SHELL_TITLE", "first", f10(2, 2), f10(0.5), "second", f10(3, 16), f10(0.5)]
    sh = ["*PART", "a", f10(2, 2, 1), "*PART", "b", f10(3, 3, 1), "*ELEMENT_SHELL", el(11, 2, 1, 2, 3, 4), el(12, 3, 5, 6, 7, 8)]
    rc, o, _ = run(BASE + sh + sec)
    b = first(o, "*SECTION_SHELL_TITLE")
    check("★*SECTION_SHELL_TITLE 한 블록에 섹션이 둘 — 둘째의 ELFORM 16 도 -16 이 되고 제목은 그대로다", [b[0], b[3]] == ["first", "second"] and [cells(b[1])[:2], cells(b[4])[:2]] == [["2", "2"], ["3", "-16"]] and "ELFORM 0" not in run.why("*SECTION_SHELL_TITLE"), (b, run.why("*SECTION_SHELL_TITLE")))
    run(BASE + ["*HOURGLASS", f10(1, 1, 0.05), f10(2, 6, 0.05)])
    check("*HOURGLASS 한 블록의 둘째 줄도 본다", "IHQ 1" in run.why("*HOURGLASS") and "IHQ 6" in run.why("*HOURGLASS"), run.why("*HOURGLASS"))
    # 소문자로 적은 이름 — starter 는 *define_table 에 딸린 곡선을 찾지 못한다(오류 781)
    low = ["*define_table", f10(41), "%20g" % 0, "%20g" % 100, "*define_curve", f10(42), "%20g%20g" % (0, 250), "%20g%20g" % (1, 400), "*define_curve", f10(43), "%20g%20g" % (0, 350), "%20g%20g" % (1, 500),
           "*mat_piecewise_linear_plasticity_title  ", "Steel *mat_x", f10(8, "7.85E-09", 2.1e5, 0.3), f10(0.0, 0.0, 41), f10(0.0), f10(0.0)]
    rc, o, _ = run([l.lower() if l[:1] == "*" else l for l in BASE + sh + sec] + ["*part", "q", f10(8, 1, 8), "*element_solid", el(8, 8, *range(1, 9))] + low)
    heads = [l for l in o.raw.split("\n") if l[:1] == "*"]
    check("★소문자로 적은 이름을 대문자로 — 제목의 글은 그대로", heads and all(l == l.upper() for l in heads) and "*DEFINE_TABLE" in o.keys() and first(o, "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE")[0] == "Steel *mat_x" and run.cls("*DEFINE_TABLE") == "exact", heads)
    rc, o, _ = run([l.lower() if l[:1] == "*" else l for l in longer(BASE)] + ["*mat_elastic -", f10(8, "7.85E-09", 2.1e5, 0.3), "*part", "q", "%20d%20d%20d" % (8, 1, 8), "*element_solid", "".join("%20d" % x for x in (8, 8, 1, 2, 3, 4, 5, 6, 7, 8))], head="*KEYWORD LONG=Y")
    check("★폭 표지가 붙은 소문자 이름도", "*MAT_ELASTIC -" in o.raw.split("\n"), [l for l in o.raw.split("\n") if l[:1] == "*"])
    # 접촉의 상대 쪽 두께만 적은 카드
    for name, third, want in (("SBST 만", (0.0, 0.0, 0.0, 0.7), (0, 0, 0, .7, 1.0)), ("둘 다", (0.0, 0.0, 0.5, 0.7), (0, 0, .5, .7)), ("없음", (0.0,), (0,))):
        rc, o, _ = run(TWO + ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 2, 3, 3), f10(0.1), f10(*third)])
        r = [float(x or 0) for x in cells(first(o, "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE")[2])]
        check("★접촉의 두께 칸(%s) — SBST 만 있으면 SFSAT 1.0 을 적어야 읽힌다" % name, tuple(r[:len(want)]) == want and not any(r[len(want):]), r)
    # LONG 덱의 접촉 — SSTYP · SSID 를 제 칸(20 칸)에서 읽는다
    pair = lambda *v: ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(*v), f10(0.1), f10(0.0, 0.0, 0.0, 0.7)]
    rc, o, _ = run(longer(TWO + pair(1, 2, 3, 3)), head="*KEYWORD LONG=Y")
    r = [cells(l, 20) for b in o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE") for l in b]
    check("LONG 덱의 접촉이 남고 두께 칸도 제자리에 적힌다", len(r) == 3 and r[0][:4] == ["1", "2", "3", "3"] and [float(x or 0) for x in r[2][:5]] == [0, 0, 0, .7, 1.0], (r, run.why("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE")))
    ale = TWO + ["*PART", "air", f10(4, 4, 4), "*SECTION_SOLID", f10(4, 11), "*MAT_NULL", f10(4, "1.0E-12"), "*NODE"] + [node(i + 201, c[0] + 9, c[1], c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(4, 4, *range(201, 209))]
    rc, o, _ = run(longer(ale + pair(1, 4, 3, 3) + pair(1, 2, 3, 3)), head="*KEYWORD LONG=Y")
    r = [cells(b[0], 20)[:4] for b in o.of("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE")]
    check("★LONG 덱에서도 흐르는 파트의 접촉만 뺀다", run.rep["target_detail"]["parts_left_out"] == [4] and r == [["1", "2", "3", "3"]], (r, run.rep["target_detail"]))


UNSOLVED = ["*PARAMETER_EXPRESSION", "I nope    foo(1)"]      # 정의는 있는데 식을 풀 수 없는 변수


def par(*pairs, kw="*PARAMETER"):
    """이름과 값 — 10 칸씩(이름의 첫 글자는 형)"""
    return [kw] + ["%-10s%10s" % (n, v) for n, v in pairs]


def variables(run):
    """변수 — 값을 풀어 쓰인 자리에 적는다. starter 는 번호가 변수인 세트를 읽지만 우리가 0 으로 읽어 뺐고(속도가 모델 전체에), _MUTABLE 등은 starter 가 거절한다(2026-12-23 잼)."""
    print("M 변수")
    clean = lambda o: "&" not in "".join(l for l in o.raw.split("\n") if not l.startswith("$")) and not any(k.startswith("*PARAMETER") for k in o.keys())
    nset, pset, seg = (lambda i: ["*SET_NODE_LIST", f10(i), f10(1, 2)]), (lambda i: ["*SET_PART_LIST", f10(i), f10(1)]), (lambda i: ["*SET_SEGMENT", f10(i), f10(1, 2, 3, 4)])
    uses = [(nset, lambda i: ["*INITIAL_VELOCITY", f10(i), f10(1.0, 2.0, 3.0)]), (nset, lambda i: ["*RIGIDWALL_PLANAR", f10(i), f10(0.0, 0.0, -5.0, 0.0, 0.0, 1.0)]),
            (nset, lambda i: ["*BOUNDARY_SPC_SET", f10(i, 0, 1)]), (nset, lambda i: ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(i, 3, 2, 3, 1.0)]),
            (nset, lambda i: ["*LOAD_NODE_SET", f10(i, 1, 3, 2.5)]), (nset, lambda i: ["*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, i)]), (nset, lambda i: ["*CONSTRAINED_NODE_SET", f10(i, 7)]),
            (pset, lambda i: ["*INITIAL_VELOCITY_GENERATION", f10(i, 1, 0.0, 1.0, 2.0, 3.0), f10(0.0)]), (pset, lambda i: ["*LOAD_BODY_PARTS", f10(i), "*LOAD_BODY_Z", f10(3, 9810.0)]), (seg, lambda i: ["*LOAD_SEGMENT_SET", f10(i, 3, 2.5)])]
    for make, use in uses:
        kw = use(0)[0]
        for name, a, b in (("세트와 카드가 다 변수", "&sid", "&sid"), ("세트만 변수", "&sid", 42), ("카드만 변수", 42, "&SID")):
            rc, o, _ = run(TWO + CV + par(("I sid", 42)) + make(a) + use(b))
            check("★%s — %s: 원본과 같은 카드가 남는다" % (kw, name), clean(o) and o.of(make(0)[0]) == [make(42)[1:]] and [l for l in o.of(kw)[0]] == use(42)[1:len(o.of(kw)[0]) + 1] and run.cls(kw) == "exact" and run.cls(make(0)[0]) == "exact" and run.cls("*PARAMETER") == "exact",
                  (o.of(kw), o.of(make(0)[0]), run.why(kw)))
    # 우리가 짓는 번호와 겹치지 않는다
    ids = lambda o, kw: [whole(cells(b[0])[0]) for b in o.of(kw)]
    rc, o, _ = run(TWO + par(("I lc", 78)) + ["*DEFINE_CURVE", f10(77), "%20g%20g" % (0, 1), "%20g%20g" % (9, 1), "*DEFINE_CURVE", f10("&lc"), "%20g%20g" % (0, 5), "%20g%20g" % (9, 5)] + nset(11) + ["*BOUNDARY_PRESCRIBED_MOTION_SET", f10(11, 3, 2, 77, 1.0, 0, 0.0, 0.25)])
    check("★BIRTH 로 짓는 새 곡선은 변수로 적은 번호 78 을 피한다(그대로면 오류 79)", set(ids(o, "*DEFINE_CURVE")) == {77, 78, 79} and curves(o)[78] == [(0, 5), (9, 5)] and cells(o.of("*BOUNDARY_PRESCRIBED_MOTION_SET")[0][0])[3] == "79", ids(o, "*DEFINE_CURVE"))
    rc, o, _ = run(TWO + ["*NODE", node(401, 9, 9, 9, 7)] + par(("I nid", 12)) + nset(11) + nset("&nid") + ["*BOUNDARY_SPC_SET", f10("&nid", 0, 1)])
    s = sets(o, "*SET_NODE_LIST")
    rows = [cells(l) for b in o.of("*BOUNDARY_SPC_SET") for l in b]
    check("★새 세트도 변수로 적은 번호 12 를 피한다", len(s) == 3 and s.get(12) == {1, 2} and ["12", "0", "1"] in [r[:3] for r in rows] and {401} in s.values(), (s, rows))
    # 식 — 정수끼리는 정수 셈, 앞의 - 가 ** 보다 먼저(Vol_I *PARAMETER_EXPRESSION Remark 2 · 3)
    for text, want in (("3*14", 42), ("85/2", 42), ("-6**2+6", 42), ("max(42,7)", 42), ("mod(142,100)", 42), ("nint(41.7)", 42), ("int(42.9)", 42), ("(5+2)*&six", 42), ("abs(-42)", 42), ("2**3**2-470", 42)):
        rc, o, _ = run(TWO + par(("I six", 6)) + ["*PARAMETER_EXPRESSION", "%-10s%s" % ("I sid", text)] + nset("&sid") + ["*BOUNDARY_SPC_SET", f10("&sid", 0, 1)])
        check("*PARAMETER_EXPRESSION %s → %d" % (text, want), clean(o) and list(sets(o, "*SET_NODE_LIST")) == [want] and cells(o.of("*BOUNDARY_SPC_SET")[0][0])[0] == str(want), o.of("*BOUNDARY_SPC_SET"))
    vel = lambda *v: ["*INITIAL_VELOCITY", f10(11), f10(*v)]
    for name, cards, want in (("음수로 쓴 자리", par(("R v", 48.5)) + vel(0.0, 0.0, "-&v"), -48.5), ("칸에 적은 식", par(("R v", 24.0)) + vel(0.0, 0.0, "<-2*&v>"), -48), ("음수로 쓴 식", par(("R v", 24.0)) + vel(0.0, 0.0, "-<2*&v>"), -48),
                              ("정수 나눗셈은 버린다", ["*PARAMETER_EXPRESSION", "%-10s%s" % ("R v", "7/2*2.5")] + vel(0.0, 0.0, "&v"), 7.5),
                              ("_MUTABLE", par(("R v", 1.5), kw="*PARAMETER_MUTABLE") + par(("R v", 2.5), kw="*PARAMETER_MUTABLE") + vel(0.0, 0.0, "&v"), 2.5), ("두 번 정의 — 앞의 값", par(("R v", 1.5)) + par(("R v", 2.5)) + vel(0.0, 0.0, "&v"), 1.5),
                              ("*PARAMETER_DUPLICATION 2 — 뒤의 값", ["*PARAMETER_DUPLICATION", f10(2)] + par(("R v", 1.5)) + par(("R v", 2.5)) + vel(0.0, 0.0, "&v"), 2.5), ("쓴 뒤에 정의", vel(0.0, 0.0, "&v") + par(("R v", 7.5)), 7.5),
                              ("이름의 대소문자", par(("R Vz", 7.5)) + vel(0.0, 0.0, "&vZ"), 7.5), ("한 줄에 넷", ["*PARAMETER", f10("Ra", 1.0, "Rb", 2.0, "Rc", 3.0, "Rv", 7.5)] + vel(0.0, 0.0, "&v"), 7.5), ("쉼표", ["*PARAMETER", "R a, 1.0, R v, 7.5"] + vel(0.0, 0.0, "&v"), 7.5), ("쉼표로 적은 카드", par(("R v", 7.5)) + ["*INITIAL_VELOCITY", f10(11), "0.0,0.0,&v"], 7.5),
                              ("뒤에서 정의한 이름을 쓰는 식", ["*PARAMETER_EXPRESSION", "%-10s%s" % ("R v", "&w*3")] + par(("R w", 2.5)) + vel(0.0, 0.0, "&v"), 7.5)):
        rc, o, _ = run(TWO + nset(11) + cards)
        r = first(o, "*INITIAL_VELOCITY")[1]
        r = (r.split(",") if "," in r else cells(r)) + [""] * 3
        check("변수의 값 — %s" % name, clean(o) and "&" not in r[2] and float(r[2] or 0) == want, (r, o.keys()))
    check("두 번 정의한 변수는 앞의 값을 썼다고 말한다", run(TWO + nset(11) + par(("R v", 1.5)) + par(("R v", 2.5)) + vel(0.0, 0.0, "&v")) and run.cls("*PARAMETER", 1) == "approx" and "앞의 값" in run.why("*PARAMETER", 1) and run.cls("*PARAMETER") == "exact", run.why("*PARAMETER", 1))
    rc, o, _ = run(["*NODE"] + NODES[:-1] + ["%8d%16s%16.7e%16s" % (8, "&zero", 1, "&ninechars")] + SOLID + ["*PART", "R&D <b>", f10(1, 1, "&m")] + SEC + MAT + END + par(("R zero", 0.0), ("Rninechars", 1.0), ("I m", 1)))
    n8 = [l for l in o.of("*NODE")[0] if l.startswith("       8")][0] if o else ""
    check("★절점 좌표의 변수도 값으로 적는다 · 제목의 & 는 그대로다", rc in (0, 3) and [float(n8[8 + 16 * k:24 + 16 * k]) for k in range(3)] == [0, 1, 1] and o.of("*PART")[0] == ["R&D <b>", f10(1, 1, 1)], (n8, o and o.of("*PART"), run.log[-200:]))
    run(BASE + ["*PART", "&ref part", f10(9, 1, 1)])
    check("제목이 & 로 시작해도 변수라 하지 않는다", run.cls("*PART", 1) == "exact" and "변수" not in run.why("*PART", 1), run.why("*PART", 1))
    for text, cls in (("1234.5678901234", "exact"), ("-1.2345678901E-05", "approx")):
        rc, o, _ = run(TWO + nset(11) + ["*PARAMETER", "R v, " + text] + vel(0.0, 0.0, "&v"))
        r = cells(first(o, "*INITIAL_VELOCITY")[1])
        check("열 칸에 들지 않는 값 %s — 줄여 적고, 자릿수가 눈에 띄게 줄면 말한다" % text, "&" not in r[2] and abs(float(r[2]) / float(text) - 1) < 1e-3 and run.cls("*INITIAL_VELOCITY") == cls and ("줄여 적었다" in run.why("*INITIAL_VELOCITY")) == (cls == "approx"), (r, run.why("*INITIAL_VELOCITY")))
    rc, o, _ = run(longer(TWO + nset("&s") + ["*BOUNDARY_SPC_SET", f10("&s", 0, 1)]) + ["*PARAMETER", "%-20s%20s" % ("I s", 42)], head="*KEYWORD LONG=Y")
    check("LONG 덱의 변수 — 20 칸에 적는다", clean(o) and first(o, "*SET_NODE_LIST")[0].split() == ["42"] and len(first(o, "*SET_NODE_LIST")[0]) == 20 and run.cls("*BOUNDARY_SPC_SET") == "exact", (o.of("*SET_NODE_LIST"), run.why("*BOUNDARY_SPC_SET")))
    rc, o, _ = run(TWO + ["*PARAMETER+", "%-20s%20s" % ("I s", 42)] + nset("&s") + ["*BOUNDARY_SPC_SET", f10("&s", 0, 1)])
    check("20 칸 카드(+)로 적은 정의", clean(o) and list(sets(o, "*SET_NODE_LIST")) == [42] and run.cls("*PARAMETER") == "exact" and run.cls("*BOUNDARY_SPC_SET") == "exact", (o.keys(), run.why("*PARAMETER")))
    # 지역 변수는 그 파일과 그 파일이 끌어온 파일에서만
    def inc(name, cards):
        path = os.path.join(run.root, name)
        with open(path, "w") as f:
            f.write("\n".join(["*KEYWORD"] + cards + ["*END", ""]))
        return ["*INCLUDE", path]

    sub = inc("var_sub.k", nset("&s"))
    top = lambda i: inc("var_top%d.k" % i, par(("I s", i), kw="*PARAMETER_LOCAL") + nset("&s"))
    rc, o, _ = run(TWO + par(("I s", 40)) + top(41) + top(42) + nset("&s"))
    check("★지역 변수 — 파일마다 제 값, 밖은 전역의 값", set(sets(o, "*SET_NODE_LIST")) == {40, 41, 42}, list(sets(o, "*SET_NODE_LIST")))
    rc, o, _ = run(TWO + par(("I s", 40)) + inc("var_nest.k", par(("I s", 43), kw="*PARAMETER_LOCAL") + sub))
    check("지역 변수는 끌어온 파일에도 보인다", list(sets(o, "*SET_NODE_LIST")) == [43], list(sets(o, "*SET_NODE_LIST")))
    # 정의는 있는데 값을 풀지 못한 이름 — 빼지 않고 확인하지 못했다고 말한다
    rc, o, _ = run(TWO + par(("I a", 1)) + UNSOLVED + nset("&nope") + vel(1.0, 2.0, 3.0) + ["*BOUNDARY_SPC_SET", f10("&nope", 0, 1)])
    check("★값을 모르는 변수 — 세트도 그것을 쓰는 카드도 남기고 approx 로 말한다", o.of("*SET_NODE_LIST") == [nset("&nope")[1:]] and "*PARAMETER" in o.keys() and all(run.cls(k) == "approx" and "확인하지 못했다" in run.why(k) for k in ("*SET_NODE_LIST", "*INITIAL_VELOCITY", "*BOUNDARY_SPC_SET")) and "덱에 없다" not in run.why("*INITIAL_VELOCITY"),
          [run.why(k) for k in ("*SET_NODE_LIST", "*INITIAL_VELOCITY", "*BOUNDARY_SPC_SET")])
    rc, o, _ = run(TWO + RIGID3 + UNSOLVED + ["*BOUNDARY_SPC_SET", f10("&nope", 0, 1)])
    check("번호를 모르는 세트를 세트 0 이라 하지 않는다", "세트 0" not in run.why("*BOUNDARY_SPC_SET") and "강체 절점이 섞였는지" in run.why("*BOUNDARY_SPC_SET"), run.why("*BOUNDARY_SPC_SET"))
    rc, o, _ = run(TWO + par(("I a", 1)) + UNSOLVED + ["*PART", "who", f10("&nope", 1, 1), "*ELEMENT_SOLID", el(9, 9, *range(1, 9)), "*INITIAL_VELOCITY_RIGID_BODY", f10(8, 1.0)])
    check("번호를 모르는 파트가 있으면 파트를 가리키는 카드를 빼지 않는다", "*INITIAL_VELOCITY_RIGID_BODY" in o.keys() and run.cls("*INITIAL_VELOCITY_RIGID_BODY") == "approx" and "확인하지 못했다" in run.why("*ELEMENT_SOLID", 2), (run.why("*INITIAL_VELOCITY_RIGID_BODY"), run.why("*ELEMENT_SOLID", 2)))
    rc, o, _ = run(TWO + ["*PARAMETER", "%-10s%10s" % ("R x", "<foo(1)>")] + nset(11) + par(("R w", 5.0), kw="*PARAMETER_MUTABLE") + vel("&x", 0.0, "&w"))
    check("starter 가 거절하는 변수 꼴은 풀지 못한 참조가 남아도 뺀다(푼 값은 적는다)", "*PARAMETER_MUTABLE" not in o.keys() and "*PARAMETER" in o.keys() and run.cls("*PARAMETER_MUTABLE") == "dropped" and cells(first(o, "*INITIAL_VELOCITY")[1])[2] == "5.0", (o.keys(), o.of("*INITIAL_VELOCITY")))
    # 요소 줄 — 칸은 정수 폭과 실수 폭이 섞인다. 값이 이름보다 길어도 제 칸 안에 적는다
    row = lambda w, *v: "".join(("%%%ds" % n) % x for n, x in zip(w, v))
    cut = lambda w, l: [l[sum(w[:k]):sum(w[:k + 1])].strip() for k in range(len(w))]
    lets = par(("R mb", "1.5e-6"), ("I p", 101), ("R m", 9.5), ("I big", 123456789)) + ["*PARAMETER", "R mass_bat, 2.5e-6", "R t, 1.23456789012", "I thickness, 2"]
    quad = lambda head, *r: ["*NODE"] + [node(i + 501, c[0], c[1], 9) for i, c in enumerate(CUBE[:4])] + ["*PART", "s", f10(8, 8, 1), "*SECTION_SHELL", f10(8, 2), f10(1.0, 1.0, 1.0, 1.0), head] + list(r)
    MW, DW, TW, IW = (8, 8, 16, 8), (8, 8, 8, 8, 8, 16, 8, 16), (16,) * 5, (8,) * 10
    rows = [("질량 — 이름보다 긴 값", "*ELEMENT_MASS", MW, (901, 5, "&mb", ""), ("1.5e-6", 2), []), ("질량 — 두 정수 칸에 걸친 이름", "*ELEMENT_MASS", MW, (901, 5, "&mass_bat", ""), ("2.5e-6", 2), []),
            ("질량 — 왼쪽 맞춤", "*ELEMENT_MASS", MW, (901, 5, "%-16s" % "&m", ""), ("9.5", 2), []), ("질량 — 가운데", "*ELEMENT_MASS", MW, (901, 5, "%-9s" % "&mass_bat", ""), ("2.5e-6", 2), []),
            ("질량 — 뒤 칸에 파트", "*ELEMENT_MASS", MW, (901, 5, "&mb", 1), ("1.5e-6", 2), []), ("파트의 질량", "*ELEMENT_MASS_PART", (8, 16, 16, 8), (1, "&mb", "", ""), ("1.5e-6", 1), []),
            ("스프링의 배율", "*ELEMENT_DISCRETE", DW, (801, 1, 1, 101, 0, "&mb", 0, "0.0"), ("1.5e-6", 5), []), ("스프링의 어긋남", "*ELEMENT_DISCRETE", DW, (801, 1, 1, 101, 0, "1.0", 0, "&mass_bat"), ("2.5e-6", 7), []),
            ("솔리드의 PID", "*ELEMENT_SOLID", IW, (9, "&p", *range(1, 9)), ("101", 1), ["*PART", "p", f10(101, 1, 1)]), ("솔리드의 PID — 왼쪽 맞춤", "*ELEMENT_SOLID", IW, (9, "%-8s" % "&p", *range(1, 9)), ("101", 1), ["*PART", "p", f10(101, 1, 1)])]
    for name, kw, w, cells_, (want, at), more in rows:
        rc, o, _ = run(TWO + lets + more + [kw, row(w, *cells_)])
        got = cut(w, o.of(kw)[-1][-1]) if o else []
        check("★요소 줄의 변수 — %s" % name, rc in (0, 3) and got[:at] + got[at + 1:] == [str(x).strip() for k, x in enumerate(cells_) if k != at] and got[at] == want and "변수" not in run.why(kw), (rc, got, run.log[-200:]))
    for name, kw, line, want in (("두께 — 짧은 이름", "THICKNESS", row(TW, "&t", "&t", 1.5, "&t", ""), ["1.23456789012", "1.23456789012", "1.5", "1.23456789012", ""]), ("두께 — 정수 칸에 걸친 정수 변수", "THICKNESS", row(TW, "%-16s" % "&thickness", "%-12s" % "&thickness", 1.5, 1.5, ""), ["2", "2", "1.5", "1.5", ""]),
                                 ("각", "BETA", row(TW, 1.0, 1.0, 1.0, 1.0, "&t"), ["1.0", "1.0", "1.0", "1.0", "1.23456789012"])):
        kw = "*ELEMENT_SHELL_" + kw
        rc, o, _ = run(TWO + lets + quad(kw, row(IW[:6], 9, 8, 501, 502, 503, 504), line))
        check("★요소 줄의 변수 — 셸의 %s" % name, rc in (0, 3) and [x for x in cut(TW, o.of(kw)[0][1])] == want and "줄여" not in run.why(kw), (rc, o and o.of(kw), run.log[-200:]))
    for head, iw in (("*KEYWORD I10=Y", 10), ("*KEYWORD LONG=Y", 20)):
        w, body = (iw, iw, 20 if iw == 20 else 16, iw), ["*NODE"] + [row((iw,) + ((20,) * 3 if iw == 20 else (16,) * 3), i + 1, *c) for i, c in enumerate(CUBE)]
        body += ["*ELEMENT_SOLID", row((iw,) * 10, 1, 1, *range(1, 9)) if iw == 10 else row((20,) * 10, 1, 1, *range(1, 9))] + (longer if iw == 20 else list)(PART + SEC + MAT + END + par(("I n", 5))) + (["*PARAMETER", "%-20s%20s" % ("R mb", "1.5e-6")] if iw == 20 else par(("R mb", "1.5e-6")))
        rc, o, _ = run(body + ["*ELEMENT_MASS", row(w, 901, "&n", "&mb", "")], head=head)
        check("요소 줄의 변수 — %s" % head[9:], rc in (0, 3) and cut(w, first(o, "*ELEMENT_MASS")[0]) == ["901", "5", "1.5e-6", ""], (rc, o and o.of("*ELEMENT_MASS"), run.log[-200:]))
    tri = quad("*ELEMENT_SHELL", row((8,) * 5, 9, 8, 501, 502, "&big"))
    for name, cards in (("정수 칸", ["*ELEMENT_SOLID", row(IW, 9, "&big", *range(1, 9))]), ("빈 칸 앞의 정수 칸", tri), ("층 줄 — 칸을 모른다", ["*ELEMENT_TSHELL_COMPOSITE", el(9, 2, *range(101, 109)), row((10, 10), 1, "&t")]), ("층 줄 — 0.0 으로 줄지 않는다", ["*ELEMENT_TSHELL_COMPOSITE", el(9, 2, *range(101, 109)), row((10, 10), 1, "&mb")])):
        rc, o, rep = run(TWO + lets + cards)
        check("★값이 칸에 들지 않으면 옆 칸에 넘쳐 적지 않고 rc 1 · 까닭이 맞다 — %s" % name, rc == 1 and o is None and "값으로 적지 못했다" in rep["error"] and "칸에 들지 않는다" in rep["error"] and "m.k:" in rep["error"], (rc, rep.get("error")))
    rc, o, _ = run(TWO + par(("R lay", 1.5)) + ["*ELEMENT_TSHELL_COMPOSITE", el(9, 2, *range(101, 109)), row((10, 10), 1, "&lay")])
    check("층 줄 — 칸을 모르므로 낱말의 자리 안에서 오른쪽 끝에 맞춘다", o is not None and cut((10, 10, 10), o.of("*ELEMENT_TSHELL_COMPOSITE")[0][1]) == ["1", "1.5", ""], (rc, o and o.of("*ELEMENT_TSHELL_COMPOSITE")))
    rc, o, rep = run(TWO + quad("*ELEMENT_SHELL_THICKNESS", row(IW[:6], 9, 8, 501, 502, 503, 504), row(TW, "%-16s" % "&thicknope", 1.5, 1.5, 1.5, "")))
    check("정수 칸에 걸친 정의 없는 이름 — 자르지 않은 이름을 말한다(rc 1)", rc == 1 and o is None and "&thicknope" in rep["error"], (rc, rep.get("error")))
    rc, o, _ = run(["*NODE"] + NODES[:-1] + ["%8d%16s%16s%16s" % (8, 0, "&nope", 1)] + SOLID + PART + SEC + MAT + END)
    check("절점 좌표의 변수를 풀지 못하면 rc 1", rc == 1 and o is None and "&" in run.log, run.log[-300:])


def undefined(run):
    """정의가 어디에도 없는 변수를 쓰는 카드는 블록째 빼고 못 옮김과 변수 이름을 적는다(사용자 결정 2026-12-23). 읽지 못한 글이 있어 정의를 확인할 수 없으면 앞처럼 남긴다."""
    print("O 정의 없는 변수")
    nset, vel = (lambda i, *n: ["*SET_NODE_LIST", f10(i), f10(*(n or (1, 2)))]), (lambda *v: ["*INITIAL_VELOCITY", f10(11), f10(*v)])
    IV, D, NO = "*INITIAL_VELOCITY", TWO + nset(11), "정의가 덱과 끌어온 파일에 없다"
    gone = lambda o, kw, name, i=0: o is not None and kw not in o.keys() and run.cls(kw, i) == "dropped" and "변수 " + name in run.why(kw, i) and NO in run.why(kw, i) and "값을 풀지 못했다" not in run.why(kw, i)

    def inc(name, cards, raw=None):
        path = os.path.join(run.root, name)
        with open(path, "w") as f:
            f.write(raw or "\n".join(["*KEYWORD"] + cards + ["*END", ""]))
        return ["*INCLUDE", path]

    v = par(("R v", 7.5))
    for name, cards, said in (("칸 하나", vel(0.0, 0.0, "&nope"), "&nope"), ("대문자", vel(0.0, 0.0, "&NOPE"), "&NOPE"), ("-&이름", vel(0.0, 0.0, "-&nope"), "&nope"), ("왼쪽 맞춤", vel(0.0, 0.0, "&nope     "), "&nope"),
                              ("앞 칸에 붙은 열 칸", vel(0.0, "&nope12345", 1.0), "&nope12345"), ("뒤 칸도 꽉 찬 열 칸", vel(0.0, "&nope12345", "1234567.89"), "&nope12345"), ("쉼표 줄", [IV, "11", "0.0,0.0,&nope"], "&nope"), ("이름 둘", vel("&aa", "&nope", "&aa"), "&aa · &nope"),
                              ("고정폭의 식", vel(0.0, 0.0, "<2*&nope>"), "&nope"), ("& 없이 쓴 식", vel(0.0, 0.0, "-<nope+1>"), "&nope"), ("쉼표 줄의 식 — 하나만 없다", v + [IV, "11", "0.0,0.0,<max(v,nope)>"], "&nope"),
                              ("*END 뒤의 정의", vel(0.0, 0.0, "&v") + ["*END"] + v, "&v"), ("형 글자를 이름에 넣어 부른 것", par(("rv", 7.5)) + vel(0.0, 0.0, "&rv"), "&rv"),
                              ("다른 파일의 지역 변수", inc("u_loc.k", par(("R v", 7.5), kw="*PARAMETER_LOCAL")) + vel(0.0, 0.0, "&v"), "&v(다른 파일의 *PARAMETER_LOCAL 은 여기서 보이지 않는다)")):
        rc, o, _ = run(D + cards)
        check("★정의 없는 변수 — %s: 카드를 빼고 이름을 말한다" % name, rc == 3 and gone(o, IV, said + " 의 정의가") and not any(k.startswith("*PARAMETER") for k in o.keys()) and "*SET_NODE_LIST" in o.keys(), (rc, run.why(IV), o and o.of(IV)))
    for kw in ("*PARAMETER_LOCAL", "*PARAMETER_MUTABLE", "*PARAMETER_NOECHO", "*PARAMETER_NOECHO_LOCAL", "*PARAMETER_EXPRESSION", "*PARAMETER_EXPRESSION_LOCAL", "*PARAMETER_EXPRESSION_MUTABLE", "*PARAMETER_EXPRESSION_NOECHO", "*PARAMETER_TYPE"):
        rc, o, _ = run(D + vel(0.0, 0.0, "&v") + [kw, "%-10s%10s" % ("Iv" if kw.endswith("TYPE") else "Rv", 7)])
        check("%s 로 정의한 변수는 쓰임보다 뒤에 있어도 정의가 있다" % kw, run.cls(IV) == "exact" and float(cells(first(o, IV)[1])[2]) == 7, (run.why(IV), o and o.of(IV)))
    # 정의가 정의 없는 변수를 쓰면 그 변수도 값이 없다
    expr = lambda *l: ["*PARAMETER_EXPRESSION"] + ["%-10s%s" % x for x in l]
    for name, cards, kw in (("식", expr(("R v", "&nope*2")), "*PARAMETER_EXPRESSION"), ("두 다리", expr(("R u", "nope+1"), ("R v", "&u*2")), "*PARAMETER_EXPRESSION"), ("값 칸", par(("R v", "&nope")), "*PARAMETER")):
        rc, o, _ = run(D + cards + vel(0.0, 0.0, "&v"))
        check("★정의의 %s이 정의 없는 변수를 쓰면 — 쓰는 카드도 그 정의도 못 옮김이다" % name, gone(o, IV, "&nope(&v 의 정의가 쓴다)") and gone(o, kw, "&nope") and "쓰인 자리에 적었다" not in run.why(kw), (run.why(IV), run.why(kw)))
    rc, o, _ = run(D + expr(("R v", "&nope*2"), ("R w", "3*2.0")) + vel(0.0, 0.0, "&w"))
    check("쓰지 않는 정의라도 못 옮김으로 말하고, 같은 블록의 다른 정의는 값으로 적는다", gone(o, "*PARAMETER_EXPRESSION", "&nope") and run.cls(IV) == "exact" and float(cells(first(o, IV)[1])[2]) == 6 and "함께 빠졌다" not in run.why("*PARAMETER_EXPRESSION"), (run.why("*PARAMETER_EXPRESSION"), o.of(IV)))
    # 정의가 없다고 할 수 없는 것 — 남기고 확인하지 못했다고 말한다
    pgp = "-----BEGIN PGP MESSAGE-----\nVersion: 1\n\nhQEMA0abcdef\n-----END PGP MESSAGE-----\n"
    for name, cards in (("풀 수 없는 식", expr(("R nope", "foo(1)"))), ("서로를 쓰는 식", expr(("R nope", "&u+1"), ("R u", "&nope*2"))), ("수가 아닌 값", par(("R nope", "abc"))), ("형 글자가 없는 정의", par(("nope", 7.5))), ("이름 칸을 넘겨 적은 정의", ["*PARAMETER", "R nope  2.5e-6"]), ("이름 칸을 넘겨 적은 정의(붙인 형 글자)", ["*PARAMETER", "Rnope  2.5e-6"]), ("암호문 인클루드", inc("u_pgp.asc", [], pgp)), ("주 덱의 암호문", ["*COMMENT"] + pgp.split("\n")[:-1])):
        rc, o, _ = run(D + cards + vel(0.0, 0.0, "&nope"))
        check("정의를 확인할 수 없으면 앞처럼 남긴다 — %s" % name, rc == 3 and first(o, IV)[1].split() == ["0", "0", "&nope"] and run.cls(IV) == "approx" and "확인하지 못했다" in run.why(IV) and NO not in run.why(IV), (run.cls(IV), run.why(IV)))
    rc, o, _ = run(D + vel(0.0, 0.0, "- &nope"))
    check("칸을 통째로 차지하지 않은 &이름은 변수라고 정하지 않는다 — 앞처럼 남기고 확인하지 못했다고 말한다", IV in o.keys() and run.cls(IV) == "approx" and "확인하지 못했다" in run.why(IV) and NO not in run.why(IV), (run.cls(IV), run.why(IV)))
    rc, o, rep = run(D + ["*INCLUDE", "no_such_file.k"] + vel(0.0, 0.0, "&nope"))
    check("찾지 못한 인클루드가 있는 덱은 앞처럼 쓰지 않는다(rc 1)", rc == 1 and o is None and "no_such_file.k" in rep["error"], rep.get("error"))
    # 글이 오는 줄
    for name, kw, cards in (("첫 제목", "*DEFINE_CURVE_TITLE", ["*DEFINE_CURVE_TITLE", "&nope", f10(9), "%20g%20g" % (0, 1), "%20g%20g" % (9, 1)]), ("둘째 섹션의 제목", "*SECTION_SOLID_TITLE", ["*SECTION_SOLID_TITLE", "one", f10(8, 1), "&nope", f10(9, 1)]),
                            ("ID 줄의 제목", "*BOUNDARY_SPC_SET_ID", ["*BOUNDARY_SPC_SET_ID", f10(1) + "&nope", f10(11, 0, 1)]), ("파트 제목", "*PART", ["*PART", "&nope", f10(9, 1, 1)])):
        rc, o, _ = run(D + cards)
        i = 2 if kw == "*PART" else 0
        check("%s에 적은 &이름은 변수가 아니다" % name, len(o.of(kw)) == i + 1 and run.cls(kw, i) != "dropped" and "&nope" not in run.why(kw, i), (run.cls(kw, i), run.why(kw, i)))
    rc, o, _ = run(D + ["*BOUNDARY_SPC_SET_ID", f10("&nope") + "name", f10(11, 0, 1)])
    check("★ID 줄의 번호 칸은 제목이 아니다", gone(o, "*BOUNDARY_SPC_SET_ID", "&nope"), run.why("*BOUNDARY_SPC_SET_ID"))
    # 빼는 단위는 블록 — 함께 빠진 줄의 수
    spc = lambda *r: ["*BOUNDARY_SPC_SET"] + [f10(*x) for x in r]
    rc, o, _ = run(D + spc((11, 0, 1), (11, 0, "&nope"), (11, 0, 0, 1)) + spc((11, 0, 0, 0, 1)))
    check("★블록째 뺀다 — 함께 빠진 줄 수를 말하고 다른 블록은 남는다", o.of("*BOUNDARY_SPC_SET") == [[f10(11, 0, 0, 0, 1)]] and run.cls("*BOUNDARY_SPC_SET") == "dropped" and "다른 카드 2 장도 함께 빠졌다" in run.why("*BOUNDARY_SPC_SET") and run.cls("*BOUNDARY_SPC_SET", 1) == "exact", (o.of("*BOUNDARY_SPC_SET"), run.why("*BOUNDARY_SPC_SET")))
    lay = lambda i, t: [f10(i, 2), f10(t, t, t, t)]
    for name, kw, rows, n in (("ID 줄이 있는 구속", "*BOUNDARY_SPC_SET_ID", [f10(1) + "a", f10(11, 0, "&nope"), f10(2) + "b", f10(11, 0, 1)], 1), ("절점 강체", "*CONSTRAINED_NODAL_RIGID_BODY", [f10(50, 0, "&nope"), f10(51, 0, 11), f10(52, 0, 11)], 2),
                              ("두 줄짜리 섹션", "*SECTION_SHELL", lay(8, "&nope") + lay(9, 1.0) + lay(10, 1.0), 2), ("파트", "*PART", ["a", f10(8, 1, "&nope"), "b", f10(9, 1, 1)], 1), ("초기 속도 생성", "*INITIAL_VELOCITY_GENERATION", [f10(1, 2, "&nope"), f10(0), f10(2, 2, 0.0, 1.0), f10(0)], 1),
                              ("모래시계", "*HOURGLASS", [f10(8, 5, "&nope"), f10(9, 5, 0.05)], 1), ("출력 절점", "*DATABASE_HISTORY_NODE", [f10(1, 2, 3, 4, 5, 6, 7, 8), f10("&nope")], 1), ("값이 둘인 해석 설정", "*CONTROL_TIMESTEP", [f10(0.0, 0.9), f10("&nope")], 0),
                              ("곡선", "*DEFINE_CURVE", [f10(8), "%20s%20g" % ("&nope", 1), "%20g%20g" % (9, 1)], 0)):
        rc, o, _ = run(D + CV + [kw] + rows)
        i = sum(c["keyword"] == kw for c in run.rep["cards"]) - 1
        check("함께 빠진 카드 수 — %s: %d" % (name, n), run.cls(kw, i) == "dropped" and "&nope" in run.why(kw, i) and (" %d 장도 함께 빠졌다" % n in run.why(kw, i) if n else "함께 빠졌다" not in run.why(kw, i)), run.why(kw, i))
    rc, o, _ = run(D + ["*DATABASE_HISTORY_NODE_ID", f10(1) + "a", f10(2) + "&nope"])
    check("이름이 붙는 출력 절점 — 번호 뒤의 글은 변수가 아니다", run.cls("*DATABASE_HISTORY_NODE_ID") == "ignored" and "&nope" not in run.why("*DATABASE_HISTORY_NODE_ID"), run.why("*DATABASE_HISTORY_NODE_ID"))
    rc, o, _ = run(D + vel(0.0, 0.0, "&nope"))
    check("뺀 자리에 변수 이름을 적은 주석이 남는다", "$ [export_solver] left out: *INITIAL_VELOCITY" in o.raw and "&nope" in o.raw and "&nope" not in "".join(l for l in o.raw.split("\n") if not l.startswith("$")), [l for l in o.raw.split("\n") if "left out" in l])
    # 뺀 카드를 가리키는 카드
    cv = lambda i, *r: ["*DEFINE_CURVE", f10(i, *r), "%20g%20g" % (0, 1), "%20g%20g" % (9, 1)]
    cid = lambda n: ["*DEFINE_COORDINATE_NODES", f10(91, 1, 2, n)]
    for name, cards, kw, said in (("곡선", cv(5, 0, "&nope") + ["*LOAD_NODE_SET", f10(11, 1, 5, 2.5)], "*LOAD_NODE_SET", "옮기지 못한 곡선 5 을 가리킨다"), ("절점 세트", nset(12, 3, "&nope") + spc((12, 0, 1)), "*BOUNDARY_SPC_SET", "옮기지 못한 세트 12 을 가리킨다"),
                                  ("파트 세트의 접촉", ["*SET_PART_LIST", f10(12), f10(1, "&nope"), "*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(12, 0, 2), f10(0.1), f10(0.0)], "*CONTACT_AUTOMATIC_SINGLE_SURFACE", "옮기지 못한 세트 12 을 가리킨다"),
                                  ("좌표계", cid("&nope") + spc((11, 91, 1)), "*BOUNDARY_SPC_SET", "옮기지 못한 좌표계 91 을 가리킨다"), ("세트를 더하는 세트", nset(12, 3, "&nope") + ["*SET_NODE_ADD", f10(13), f10(11, 12)] + spc((13, 0, 1)), "*BOUNDARY_SPC_SET", "옮기지 못한 세트 13 을 가리킨다"),
                                  ("요소 없는 파트", ["*PART", "spare", f10(9, 1, "&nope"), "*DAMPING_PART_STIFFNESS", f10(9, -0.01)], "*DAMPING_PART_STIFFNESS", "옮기지 못한 파트 9 을 가리킨다")):
        rc, o, _ = run(D + cards)
        check("★뺀 %s을 가리키는 카드도 뺀다" % name, rc == 3 and kw not in o.keys() and run.cls(kw) == "dropped" and said in run.why(kw), (rc, run.why(kw)))
    rc, o, _ = run(D + cv("&nope") + ["*LOAD_NODE_SET", f10(11, 1, 77, 2.5)])
    check("★번호가 정의 없는 변수인 곡선은 파일에 없으므로 없는 곡선 77 의 하중을 남기지 않는다", "*DEFINE_CURVE" not in o.keys() and "*LOAD_NODE_SET" not in o.keys() and run.cls("*LOAD_NODE_SET") == "dropped" and "곡선 77 이 덱에 없다" in run.why("*LOAD_NODE_SET"), run.why("*LOAD_NODE_SET"))
    part2 = lambda n: ["*SET_NODE_LIST_COLLECT", f10(20), f10(n)]
    rc, o, _ = run(D + part2(3) + part2("&nope") + spc((20, 0, 1)))
    check("★같은 번호로 모으는 세트의 하나를 빼면 세트째 뺀다(멤버가 모자란 세트를 남기지 않는다)", all(run.cls("*SET_NODE_LIST_COLLECT", i) == "dropped" for i in (0, 1)) and "*BOUNDARY_SPC_SET" not in o.keys() and "옮기지 못한 세트 20" in run.why("*BOUNDARY_SPC_SET"), (run.why("*SET_NODE_LIST_COLLECT"), run.why("*BOUNDARY_SPC_SET")))
    rc, o, _ = run(D + ["*DATABASE_GLSTAT", f10("&nope"), "*CONTROL_CONTACT", f10("&nope")])
    check("출력 요청도 못 옮김이고, 어차피 못 옮기는 카드는 제 까닭 옆에 이름을 적는다", gone(o, "*DATABASE_GLSTAT", "&nope") and gone(o, "*CONTROL_CONTACT", "&nope") and "말없이 버린다" in run.why("*CONTROL_CONTACT"), (run.why("*DATABASE_GLSTAT"), run.why("*CONTROL_CONTACT")))
    rc, o, _ = run(D + ["*CONTROL_TERMINATION", f10("&nope")])
    check("끝 시각이 정의 없는 변수인 뒤 카드를 빼면 앞 카드가 그대로 쓰인다", o.of("*CONTROL_TERMINATION") == [[f10(1.0)]] and run.cls("*CONTROL_TERMINATION") == "exact" and run.cls("*CONTROL_TERMINATION", 1) == "dropped", (o.of("*CONTROL_TERMINATION"), run.why("*CONTROL_TERMINATION")))
    # 재질 — 받지 못하는 재질처럼 그 값의 탄성으로 대신한다
    base = ["*NODE"] + NODES + SOLID + PART + SEC + END
    mat24 = lambda *r: ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(1, *r), f10(0.0), f10(0.0), f10(0.0)]
    rc, o, rep = run(base + mat24("7.85E-09", "2.10E+05", 0.3, "&nope"))
    check("★항복 응력이 정의 없는 변수인 재질 — 못 옮김이고 그 밀도 · E · 푸아송비의 탄성을 넣는다", rc == 3 and "*MAT_PIECEWISE_LINEAR_PLASTICITY" not in o.keys() and [float(x) for x in cells(o.of("*MAT_ELASTIC")[0][0])] == [1, 7.85e-9, 2.1e5, .3] and run.cls("*MAT_PIECEWISE_LINEAR_PLASTICITY") == "dropped" and "변수 &nope 의 " + NO in run.why("*MAT_PIECEWISE_LINEAR_PLASTICITY") and "탄성 재질" in run.why("*MAT_PIECEWISE_LINEAR_PLASTICITY") and [e["mid"] for e in rep["target_detail"]["elastic_substitutes"]] == [1], (rc, run.why("*MAT_PIECEWISE_LINEAR_PLASTICITY"), rep.get("error")))
    rc, o, rep = run(base + mat24("7.85E-09", "&nope", 0.3))
    check("★대신할 값이 정의 없는 변수면 쓰지 않는다(rc 1)", rc == 1 and o is None and "파트 1(*MAT_PIECEWISE" in rep["error"] and "&nope" in rep["error"], (rc, rep.get("error")))
    rc, o, _ = run(BASE + ["*MAT_ELASTIC", f10(5, "7.85E-09", "&nope", 0.3)])
    check("쓰는 요소가 없는 재질은 뺄 뿐이다", rc == 3 and len(o.of("*MAT_ELASTIC")) == 1 and run.cls("*MAT_ELASTIC", 1) == "dropped" and NO in run.why("*MAT_ELASTIC", 1), run.why("*MAT_ELASTIC", 1))
    rc, o, _ = run(TWO + ["*ELEMENT_DISCRETE", el(801, 9, 1, 101), "*PART", "d", f10(9, 9, 9), "*SECTION_DISCRETE", f10(9), f10(0.0), "*MAT_SPRING_ELASTIC", f10(9, 5.0)])
    check("★스프링의 재질을 빼고 파트만 남긴 파일을 쓰지 않는다(starter 오류 178 · 179)", rc == 1 and o is None or o is not None and "*MAT_SPRING_ELASTIC" in o.keys(), (rc, o and o.keys()))
    rc, o, _ = run(base + ["*MAT_ORIENTED_CRACK", f10(1, "7.85E-09", "2.10E+05", 0.3, "&nope")])
    check("받지 못하는 재질의 다른 칸이면 앞처럼 탄성으로 대신하고 이름을 말한다", rc == 3 and len(o.of("*MAT_ELASTIC")) == 1 and "&nope" in run.why("*MAT_ORIENTED_CRACK"), run.why("*MAT_ORIENTED_CRACK"))
    # 뺀 곡선을 쓰는 재질과 표 — 남기면 starter 가 멈춘다(오류 2000 — 재 봄)
    P24, FOAM, LCSS = "*MAT_PIECEWISE_LINEAR_PLASTICITY", "*MAT_LOW_DENSITY_FOAM", lambda i, j=0: ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(1, "7.85E-09", "2.10E+05", 0.3, 250.0), f10(0.0, 0.0, i, j), f10(0.0), f10(0.0)]
    hard = lambda i, y: ["*DEFINE_CURVE", f10(i), "%20g%20s" % (0, y), "%20g%20g" % (0.5, 500)]
    for name, kw, mat in (("LCSS", P24, LCSS(5)), ("LCSR", P24, LCSS(0, 5)), ("LCSS 의 음수", P24, LCSS(-5))):
        rc, o, rep = run(base + hard(5, "&nope") + mat)
        check("★뺀 곡선을 쓰는 재질(%s) — 탄성으로 대신하고 곡선과 이름을 말한다" % name, rc == 3 and kw not in o.keys() and len(o.of("*MAT_ELASTIC")) == 1 and run.cls(kw) == "dropped" and "옮기지 못한 곡선 5 을 가리킨다" in run.why(kw) and "변수 &nope" in run.why(kw) and "탄성 재질" in run.why(kw), (rc, run.why(kw), rep.get("error")))
    rc, o, rep = run(base + hard(5, "&nope") + [FOAM, f10(1, "7.85E-09", 2.0, 5), f10(0.0)])
    check("★뺀 곡선을 쓰는 폼 — 대신할 푸아송비가 없어 쓰지 않는다(rc 1). 변수 이름을 말한다", rc == 1 and o is None and "파트 1(" + FOAM in rep["error"] and "변수 &nope" in rep["error"], (rc, rep.get("error")))
    rc, o, _ = run(base + hard(5, 250.0) + hard(5, "&nope") + LCSS(5))
    check("앞 정의가 온전한 곡선이면 재질은 그대로다", P24 in o.keys() and "*MAT_ELASTIC" not in o.keys() and len(o.of("*DEFINE_CURVE")) == 1, (o.keys(), run.why(P24)))
    table = lambda *v: ["*DEFINE_TABLE", f10(6)] + ["%20s" % x for x in v]
    for name, cards, left, said in (("곡선 하나", table(0.0, 10.0) + hard(7, "&nope") + hard(8, 260.0) + hard(9, 270.0), 2, "표의 곡선을 옮기지 못했다"), ("둘째 곡선(사이에 주석 카드)", table(0.0, 10.0) + hard(7, 250.0) + ["*COMMENT", "x"] + hard(8, "&nope") + hard(9, 270.0), 2, "표의 곡선을 옮기지 못했다"),
                                    ("가로 값", table(0.0, "&nope") + hard(7, 250.0) + hard(8, 260.0), 2, NO)):
        rc, o, _ = run(base + cards + LCSS(6))
        check("★표 — %s: 정의 없는 변수를 쓰면 표와 그 재질을 빼고 다른 곡선은 남긴다" % name, rc == 3 and "*DEFINE_TABLE" not in o.keys() and P24 not in o.keys() and len(o.of("*MAT_ELASTIC")) == 1 and len(o.of("*DEFINE_CURVE")) == left and run.cls("*DEFINE_TABLE") == "dropped" and said in run.why("*DEFINE_TABLE") and "&nope" in run.why("*DEFINE_TABLE") and "옮기지 못한 곡선 6 을 가리킨다" in run.why(P24), (rc, o and o.keys(), run.why("*DEFINE_TABLE"), run.why(P24)))
    rc, o, _ = run(base + table(0.0, 10.0) + hard(7, 250.0) + hard(8, 260.0) + hard(9, "&nope") + LCSS(6))
    check("표에 들지 않는 셋째 곡선만 빠지면 표와 재질은 그대로다", "*DEFINE_TABLE" in o.keys() and P24 in o.keys() and len(o.of("*DEFINE_CURVE")) == 2, (o.keys(), run.why("*DEFINE_TABLE")))
    rc, o, _ = run(TWO + CV + ["*NODE"] + [node(i + 301, c[0], c[1] + 5, c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(3, 3, *range(301, 309)), "*PART", "rigid", f10(3, 1, 3), "*MAT_RIGID", f10(3, "7.85E-09", "2.10E+05", 0.3), f10(1.0, "&nope", 7), f10(0.0), "*LOAD_RIGID_BODY", f10(3, 3, 3, 2.5)])
    check("★강체 재질을 빼면 그 강체에 건 하중도 빼고, 덱이 강체가 아니라고 하지 않는다", rc == 3 and "*MAT_RIGID" not in o.keys() and "*LOAD_RIGID_BODY" not in o.keys() and "강체 재질을 옮기지 못한 파트 3 을 가리킨다" in run.why("*LOAD_RIGID_BODY") and "덱 결함" not in run.why("*LOAD_RIGID_BODY"), (rc, run.why("*LOAD_RIGID_BODY")))
    # 빼면 요소가 서지 않는 카드 — 쓰지 않는다
    for name, cards, said in (("*SECTION", ["*NODE"] + NODES + SOLID + PART + ["*SECTION_SOLID", f10(1, "&nope")] + MAT + END, "파트 1(*SECTION_SOLID 의 &nope)"), ("*PART", ["*NODE"] + NODES + SOLID + ["*PART", "a", f10(1, 1, 1, 0, "&nope")] + SEC + MAT + END, "파트 1(*PART 의 &nope)"),
                              ("PID 가 변수인 *PART", BASE + ["*PART", "a", f10("&nope", 1, 1), "*ELEMENT_SOLID", el(9, 9, *range(1, 9))], "파트 9(*PART 의 &nope)")):
        rc, o, rep = run(cards)
        check("★요소가 쓰는 %s 카드면 쓰지 않고 파트와 이름을 말한다(rc 1)" % name, rc == 1 and o is None and said in rep["error"], (rc, rep.get("error")))
    rc, o, _ = run(BASE + ["*PART", "a", f10("&nope", 1, 1)])
    check("요소가 모두 제 파트를 가지면 PID 가 변수인 *PART 는 뺄 뿐이다", rc == 3 and len(o.of("*PART")) == 1 and run.cls("*PART", 1) == "dropped" and NO in run.why("*PART", 1), run.why("*PART", 1))
    rc, o, _ = run(D + par(("R veloc", 7.5)) + [IV, f10(11), f10(0.0, 0.0) + "     &veloc"])
    check("칸을 넘겨 적은 이름은 정의가 없다고 하지 않는다 — 덱에 적힌 이름으로 확인하지 못했다고 말한다", IV in o.keys() and run.cls(IV) == "approx" and "변수 &veloc 의 값을 풀지 못했다" in run.why(IV) and NO not in run.why(IV), (run.cls(IV), run.why(IV)))
    for name, cards in (("절점", ["*NODE"] + NODES[:-1] + ["%8d%16s%16s%16s" % (8, 0, "&nope", 1)] + SOLID + PART + SEC + MAT + END), ("요소", ["*NODE"] + NODES + ["*ELEMENT_SOLID", el(1, 1, *range(1, 8)) + "%8s" % "&nope"] + PART + SEC + MAT + END)):
        rc, o, rep = run(cards)
        check("★%s 줄이면 앞처럼 rc 1 이고 이름을 말한다" % name, rc == 1 and o is None and "변수 &nope" in rep["error"] and "m.k:" in rep["error"], rep.get("error"))
    rc, o, rep = run(D + vel(0.0, 0.0, "&nope"), strict="true")
    check("strict — 정의 없는 변수의 카드가 있으면 rc 1 이고 보고는 남는다", rc == 1 and o is None and run.cls(IV) == "dropped", (rc, run.cls(IV)))


def pointers(run):
    """남긴 카드가 가리키는 파트 · 강체 · 절점과 _ID 줄 — 기대값은 starter 로 잰 것이다(2026-12-23). 없는 파트나 강체가 아닌 파트의 속도는 말없이 모델 전체에 걸린다."""
    print("N 가리키는 것")
    DECK = TWO + RIGID3 + CV + ["*SET_NODE_LIST", f10(11), f10(1, 2), "*SET_NODE_LIST", f10(12), f10(3, 4), "*SET_SEGMENT", f10(13), f10(1, 2, 3, 4)]
    mass = lambda pid: "%8d%16s%16s%8d" % (pid, "0.0025", "0.0", 0)
    body = lambda pid: ["*CONSTRAINED_NODAL_RIGID_BODY", f10(pid, 0, 11)]
    rows = [("*INITIAL_VELOCITY_RIGID_BODY", lambda p: f10(p, 1.0, 2.0, 3.0), 3), ("*LOAD_RIGID_BODY", lambda p: f10(p, 3, 3, 2.5), 3), ("*BOUNDARY_PRESCRIBED_MOTION_RIGID", lambda p: f10(p, 3, 0, 3, 1.5), 3),
            ("*CONSTRAINED_EXTRA_NODES_SET", lambda p: f10(p, 11), 3), ("*CONSTRAINED_EXTRA_NODES_NODE", lambda p: f10(p, 5), 3), ("*ELEMENT_MASS_PART", mass, 1), ("*DAMPING_PART_STIFFNESS", lambda p: f10(p, -0.01), 1)]
    for kw, row, good in rows:
        for bad, why in ((99, "파트 99 이 덱에 없다"),) + (((1, "파트 1 은 강체(*MAT_RIGID)가 아니다"),) if good == 3 else ()):
            rc, o, _ = run(DECK + [kw, row(bad), row(good)])
            check("★%s 의 파트 %d — 그 줄만 빼고 말한다" % (kw, bad), o.of(kw) == [[row(good)]] and run.cls(kw) == "dropped" and why in run.why(kw).replace("강체 99", "파트 99"), (o.of(kw), run.why(kw)))
        rc, o, _ = run(DECK + [kw, row(good)])
        check("%s — 있는 파트의 줄은 그대로" % kw, o.of(kw) == [[row(good)]] and run.cls(kw) in ("exact", "approx"), run.why(kw))
    for kw, row, _ in rows[:2]:
        rc, o, _ = run(DECK + body(50) + [kw, row(50)])
        check("%s — 절점 강체의 PID 도 강체다" % kw, o.of(kw) == [[row(50)]] and run.cls(kw) == "exact", run.why(kw))
    for pairs in (((3, 99), (3, 1)), ((99, 3), (1, 3))):
        rc, o, _ = run(DECK + ["*CONSTRAINED_RIGID_BODIES"] + [f10(*x) for x in pairs])
        check("★*CONSTRAINED_RIGID_BODIES %s — 파트가 없거나 강체가 아니면 뺀다(오류 1636)" % (pairs,), "*CONSTRAINED_RIGID_BODIES" not in o.keys() and run.cls("*CONSTRAINED_RIGID_BODIES") == "dropped", o.of("*CONSTRAINED_RIGID_BODIES"))
    for kw, card in (("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 99, 3, 3)), ("*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(99, 1, 3, 3)), ("*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(99, 0, 3)), ("*INITIAL_VELOCITY_GENERATION", f10(99, 2, 0.0, 1.0))):
        rc, o, _ = run(DECK + [kw, card, f10(0.1), f10(0.0)][:3 if kw.startswith("*I") else 4])
        check("★%s %s — 파트 99 는 덱에 없다" % (kw, " ".join(card.split())), kw not in o.keys() and run.cls(kw) == "dropped" and "파트 99 이 덱에 없다" in run.why(kw), run.why(kw))
    # 흐르는 파트(ALE)를 가리키는 카드까지 — 그대로면 오류 876
    ale = ["*PART", "air", f10(4, 4, 4), "*SECTION_SOLID", f10(4, 11), "*MAT_NULL", f10(4, "1.0E-12"), "*NODE"] + [node(i + 201, c[0] + 9, c[1], c[2]) for i, c in enumerate(CUBE)] + ["*ELEMENT_SOLID", el(4, 4, *range(201, 209))]
    rc, o, _ = run(DECK + ale + ["*ELEMENT_MASS_PART", mass(4), mass(1)])
    check("★뺀 흐름 파트의 *ELEMENT_MASS_PART 줄도 뺀다", o.of("*ELEMENT_MASS_PART") == [[mass(1)]] and run.cls("*ELEMENT_MASS_PART") == "dropped" and "파트 4" in run.why("*ELEMENT_MASS_PART"), (o.of("*ELEMENT_MASS_PART"), run.why("*ELEMENT_MASS_PART")))
    rc, o, _ = run(DECK + ["*LOAD_NODE_POINT", f10("5x", 3, 3, 1.0), f10(6, 3, 3, 1.0)])
    check("★수가 아닌 번호 칸은 확인하지 못했다고 말한다", run.cls("*LOAD_NODE_POINT") == "approx" and "5x" in run.why("*LOAD_NODE_POINT") and "확인하지 못했다" in run.why("*LOAD_NODE_POINT"), run.why("*LOAD_NODE_POINT"))
    # 절점 칸 — 이음매 · 좌표계 · 보간 · 따라가는 힘
    itp = ["*CONSTRAINED_INTERPOLATION", f10(1, 5, 3)]
    swap = lambda row, k: [x if i != k else 9999 for i, x in enumerate(row)]
    joint, push, turn = [5, 101, 6, 102, 7, 103], [5, 4, 3, 1.0, 0, 5, 6, 7], [3, 8, 3, 1.0, 0, 5, 6, 7]
    for kw, bad, good in ([("*CONSTRAINED_JOINT_TRANSLATIONAL", f10(*swap(joint, k)), f10(*joint)) for k in range(6)] + [("*LOAD_NODE_POINT", f10(*swap(push, k)), f10(*push)) for k in (0, 5, 6, 7)] +
                          [("*LOAD_RIGID_BODY", f10(*swap(turn, k)), f10(*turn)) for k in (5, 6, 7)] + [("*CONSTRAINED_EXTRA_NODES_NODE", f10(3, 9999), f10(3, 5))]):
        rc, o, _ = run(DECK + [kw, bad, good])
        check("★%s %s — 절점 9999 의 줄만 빼고 말한다" % (kw, " ".join(bad.split())), o.of(kw) == [[good]] and run.cls(kw) == "dropped" and "절점 9999" in run.why(kw), (o.of(kw), run.why(kw)))
    rc, o, _ = run(DECK + ["*LOAD_NODE_POINT", f10(5, 3, 3, 1.0, 0, 9999)])
    check("DOF 3 의 M1 은 쓰이지 않는 칸이다", o.of("*LOAD_NODE_POINT") == [[f10(5, 3, 3, 1.0, 0, 9999)]], run.why("*LOAD_NODE_POINT"))
    for k in (1, 2, 3):
        rc, o, _ = run(DECK + ["*BOUNDARY_SPC_SET", f10(11, 91, 1), f10(12, 0, 1), "*DEFINE_COORDINATE_NODES", f10(*swap([91, 1, 2, 4], k))])
        check("★%d 째 절점이 없는 좌표계를 빼고 그것을 쓰는 구속의 줄까지 뺀다(오류 137)" % k, "*DEFINE_COORDINATE_NODES" not in o.keys() and o.of("*BOUNDARY_SPC_SET") == [[f10(12, 0, 1)]] and "좌표계 91" in run.why("*BOUNDARY_SPC_SET"), (o.keys(), run.why("*BOUNDARY_SPC_SET")))
    for name, rows_ in (("종속", [f10(1, 9999, 3), f10(6, 123)]), ("독립", [f10(1, 5, 3), f10(6, 123), f10(9999, 123)])):
        rc, o, _ = run(DECK + ["*CONSTRAINED_INTERPOLATION"] + rows_)
        check("★보간 구속의 %s 절점이 없으면 뺀다" % name, "*CONSTRAINED_INTERPOLATION" not in o.keys() and "절점 9999" in run.why("*CONSTRAINED_INTERPOLATION"), run.why("*CONSTRAINED_INTERPOLATION"))
    # ID 줄 하나에 카드가 여럿 — starter 는 ID 줄과 카드가 번갈아 온다고 읽는다
    five = [f10(1, 2.0 + k, 0.0, 1, 2, 3, 4) for k in range(5)]
    for kw, cards in (("*LOAD_SEGMENT_SET", [f10(13, 3, 1.0 + k) for k in range(5)]), ("*LOAD_SEGMENT", [f10(3, 1.0 + k, 0.0, 1, 2, 3, 4) for k in range(5)]), ("*CONSTRAINED_NODE_SET", [f10(11, 7), f10(12, 7)]), ("*CONSTRAINED_JOINT_SPHERICAL", [f10(5, 101), f10(6, 102)])):
        head = f10(7) + ("" if kw == "*CONSTRAINED_NODE_SET" else "name")
        for n in (1, 2, 3, 5):
            if n > len(cards):
                continue
            rc, o, _ = run(DECK + [kw + "_ID", head] + cards[:n])
            want = (kw + "_ID", [head] + cards[:1]) if n == 1 else (kw, cards[:n])
            check("%s%s_ID — ID 줄 하나에 카드 %d" % ("★" if n > 1 else "", kw, n), o.of(want[0]) == [want[1]] and (kw + "_ID" in o.keys()) == (n == 1) and run.cls(kw + "_ID") in ("exact", "approx"), (o.of(kw), o.of(kw + "_ID"), run.why(kw + "_ID")))
        pairs = [head, cards[0], head.replace("7", "8"), cards[1]]
        rc, o, _ = run(DECK + [kw + "_ID"] + pairs)
        check("★%s_ID — ID 줄과 카드가 번갈아 오는 꼴은 그대로" % kw, o.of(kw + "_ID") == [pairs] and run.cls(kw + "_ID") in ("exact", "approx"), (o.of(kw + "_ID"), run.why(kw + "_ID")))
    for bad, keep in ((0, 1), (1, 0)):
        rows_ = [f10(7) + "a", f10(13, 3, 1.0), f10(8) + "b", f10(13, 3, 2.0)]
        rows_[2 * bad + 1] = f10(99, 3, 1.0)
        rc, o, _ = run(DECK + ["*LOAD_SEGMENT_SET_ID"] + rows_)
        check("★빼는 줄의 ID 줄도 같이 뺀다 — %d 째" % (bad + 1), o.of("*LOAD_SEGMENT_SET_ID") == [rows_[2 * keep:2 * keep + 2]] and "세트 99" in run.why("*LOAD_SEGMENT_SET_ID"), o.of("*LOAD_SEGMENT_SET_ID"))
    # 한 블록에 절점 강체가 여럿
    nrb = "*CONSTRAINED_NODAL_RIGID_BODY"
    for tail, title, extra in (("", 0, []), ("_TITLE", 1, []), ("_SPC", 0, [f10(1.0, 7, 7)]), ("_SPC_TITLE", 1, [f10(1.0, 7, 7)]), ("_INERTIA", 0, [f10(5.0, 4.0, 3.0, 1.0), f10(1.0, 0.0, 0.0, 1.0, 0.0, 1.0), f10(0.0)]),
                               ("_INERTIA", 0, [f10(5.0, 4.0, 3.0, 1.0, 1), f10(1.0, 0.0, 0.0, 1.0, 0.0, 1.0), f10(0.0), f10(1.0, 0.0, 0.0, 0.0, 1.0, 0.0)])):
        one = lambda pid, sid: (["body%d" % pid] if title else []) + [f10(pid, 0, sid)] + extra
        rc, o, _ = run(DECK + [nrb + tail] + one(51, 99) + one(52, 11) + one(53, 98) + one(54, 12))
        check("★%s%s 한 블록에 넷 — 세트가 없는 둘만 뺀다" % (nrb, tail), o.of(nrb + tail) == [one(52, 11) + one(54, 12)] and "세트 99" in run.why(nrb + tail) and "세트 98" in run.why(nrb + tail), (o.of(nrb + tail), run.why(nrb + tail)))
    rc, o, _ = run(DECK + [nrb, f10(51, 77, 11), f10(52, 0, 12)])
    check("★없는 좌표계를 쓰는 절점 강체만 뺀다", o.of(nrb) == [[f10(52, 0, 12)]] and "좌표계 77" in run.why(nrb), (o.of(nrb), run.why(nrb)))
    run(DECK + [nrb, f10(51, 0, 11), f10(52, 0, 12, 0, 0, 7)])
    check("한 블록의 둘째 강체에서도 읽지 않는 칸을 말한다", "DRFLAG 7" in run.why(nrb), run.why(nrb))
    # 두 번 정의한 번호 — 세트 · 절점 강체 · 벽은 둘 다 두고 말한다(starter 가 멈춘다 — 오류 2000 · 79)
    for name, cards in (("세트", ["*SET_NODE_LIST", f10(21), f10(1, 2)]), ("강체", [nrb, f10(51, 0, 11)]),
                        ("강체 벽", ["*RIGIDWALL_PLANAR_ID", f10(4) + "w", f10(11), f10(0.0, 0.0, -5.0, 0.0, 0.0, 1.0)])):
        rc, o, _ = run(DECK + cards)
        n = len([c for c in run.rep["cards"] if c["keyword"] == cards[0]])
        ok = run.cls(cards[0], n - 1) == "exact"
        rc, o, _ = run(DECK + cards + cards)
        check("★같은 번호의 %s 를 두 번 정의한 덱을 말한다" % name, ok and [run.cls(cards[0], n - 1), run.cls(cards[0], n)] == ["dropped"] * 2 and "두 번 넘게 정의했다" in run.why(cards[0], n) and "덱 결함" in run.why(cards[0], n), (ok, run.why(cards[0], n)))

    # 그 밖의 카드는 앞의 것만 남긴다(그대로면 오류 79 이거나 말없이 하나만 쓴다)
    cs = lambda i, x, *second: ["*DEFINE_COORDINATE_SYSTEM", f10(i, 0.0, 0.0, 0.0, *x), f10(*second)]
    lc = lambda kw, i, v: [kw, f10(i), "%20g%20g" % (0, v), "%20g%20g" % (2, v)]
    twice = [("LCID", lc("*DEFINE_CURVE", 21, 1), lc("*DEFINE_CURVE", 21, 3)), ("TBID", ["*DEFINE_TABLE_2D", f10(21), "%20g%20d" % (0, 90), "%20g%20d" % (9, 90)], ["*DEFINE_TABLE_2D", f10(21), "%20g%20d" % (1, 90), "%20g%20d" % (9, 90)]), ("CID", cs(7, (1.0, 1.0, 0.0), -1.0, 1.0, 0.0), cs(7, (1.0, 0.0, 0.0), 0.0, 1.0, 0.0)),
             ("CID", ["*DEFINE_COORDINATE_VECTOR", f10(7, 1.0, 1.0, 0.0, -1.0, 1.0, 0.0)], ["*DEFINE_COORDINATE_VECTOR", f10(7, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)]), ("BOXID", ["*DEFINE_BOX", f10(9, -1.0, 4.0, -1.0, 9.0, 0.5, 9.0)], ["*DEFINE_BOX", f10(9, 0, 1, 0, 1, 0, 1)]),
             ("VID", ["*DEFINE_VECTOR", f10(5, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0)], ["*DEFINE_VECTOR", f10(5, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0)]), ("PID", ["*PART", "a", f10(8, 1, 1)], ["*PART", "b", f10(8, 1, 3)]),
             ("SECID", ["*SECTION_SHELL", f10(8, 2), f10(1.0)], ["*SECTION_SHELL", f10(8, 16), f10(2.0)]), ("MID", ["*MAT_ELASTIC", f10(8, 7.8, 210.0, 0.3)], ["*MAT_ELASTIC", f10(8, 2.7, 70.0, 0.3)]),
             ("MID", ["*MAT_VISCOELASTIC", f10(8, 1.0, 100.0, 10.0, 1.0, 5.0, 0, 0)], ["*MAT_ELASTIC", f10(8, 2.7, 70.0, 0.3)])]
    for name, one, two in twice:
        kw, kw2 = one[0], two[0]
        rc, o, _ = run(DECK + lc("*DEFINE_CURVE", 90, 1) * (name == "TBID") + one + two)
        got = [c for c in run.rep["cards"] if c["keyword"] == kw2][-1]
        first_ = [c for c in run.rep["cards"] if c["keyword"] == kw][-1 if kw != kw2 else -2]
        check("★두 번 정의한 %s(%s) — 앞의 것만 파일에 남고 뒤의 것이 dropped 다" % (name, kw2), one[1:] in o.of(kw) and two[1:] not in o.of(kw2) and got["class"] == "dropped" and got["written"] == 0 and
              "두 번 정의한다 — 앞 정의를 썼다" in " ".join(got["why"]) and "두 번" not in " ".join(first_["why"]) and "$ [export_solver] left out: %s (" % kw2 in o.raw, (got, first_, o.of(kw)))
    for kw, rows, left, n in (("*PART", [["a", f10(8, 1, 1)], ["b", f10(9, 1, 1)], ["c", f10(8, 1, 3)]], (0, 1), (3, 2)), ("*SECTION_SHELL", [[f10(8, 2), f10(1.0)], [f10(8, 16), f10(2.0)], [f10(9, 2), f10(3.0)]], (0, 2), (3, 2)),
                              ("*SECTION_SHELL_TITLE", [["a", f10(8, 2), f10(1.0)], ["b", f10(8, 16), f10(2.0)], ["c", f10(9, 2), f10(3.0)]], (0, 2), (3, 2)), ("*DEFINE_BOX", [[f10(8, 0, 1, 0, 1, 0, 1)], [f10(9, 0, 1, 0, 1, 0, 1)], [f10(8, 0, 2, 0, 2, 0, 2)]], (0, 1), (0, 0))):
        rc, o, _ = run(DECK + [kw] + sum(rows, []))
        c = [x for x in run.rep["cards"] if x["keyword"] == kw][-1]
        check("★한 블록에 두 번 적은 %s — 뒤의 것만 뺀다" % kw, o.of(kw)[-1] == sum((rows[i] for i in left), []) and (c["class"], c["items"], c["written"]) == ("dropped",) + n and "두 번 정의한다" in " ".join(c["why"]), (o.of(kw)[-1], c))
    box = lambda i, x: f10(i, 0, x, 0, x, 0, x)
    rc, o, _ = run(DECK + ["*DEFINE_BOX", box(8, 1), box(9, 1), "*DEFINE_BOX", box(9, 2), box(8, 2)])
    check("★두 줄 다 앞에서 정의한 블록은 블록째 뺀다", o.of("*DEFINE_BOX") == [[box(8, 1), box(9, 1)]] and "an earlier card defines the same number" in o.raw and run.cls("*DEFINE_BOX", 1) == "dropped", o.of("*DEFINE_BOX"))
    rc, o, _ = run(DECK + ["*MAT_ANISOTROPIC_ELASTIC", f10(8, 7.8), "", "", "*MAT_ELASTIC", f10(8, 2.7, 70.0, 0.3)])
    check("★옮기지 못한 카드도 앞 정의다 — 뒤의 것으로 바꿔 쓰지 않는다", all(not b or cells(b[0])[0] != "8" for b in o.of("*MAT_ELASTIC")) and "두 번 정의한다" in run.why("*MAT_ELASTIC", 1), (o.of("*MAT_ELASTIC"), run.why("*MAT_ELASTIC", 1)))
    rc, o, _ = run(DECK + cs(7, (1.0, 1.0, 0.0), 3.0, 1.0, 0.0) + cs(8, (1.0, 0.0, 0.0), 3.0, 0.0, 1.0) + ["*CONSTRAINED_NODAL_RIGID_BODY", f10(51, 8, 11), f10(52, 3, 12)])
    check("★좌표계의 둘째 줄(방향)은 번호가 아니다 — 다른 두 좌표계를 두 번 정의했다고 하지 않고, 없는 좌표계 3 을 있다고 하지 않는다", [run.cls("*DEFINE_COORDINATE_SYSTEM", i) for i in (0, 1)] == ["exact"] * 2 and
          "좌표계 3 " in run.why(nrb) and o.of(nrb) == [[f10(51, 8, 11)]], ([run.why("*DEFINE_COORDINATE_SYSTEM", i) for i in (0, 1)], run.why(nrb), o.of(nrb)))

    # *DEFINE_TABLE 의 값과 곡선은 자리로 짝이다 — 모자라거나 사이에 다른 카드가 끼면 starter 가 멈춘다(오류 781)
    tab, a, b, c = ["*DEFINE_TABLE", f10(70), "%20g" % 0, "%20g" % 100], lc("*DEFINE_CURVE", 71, 1), lc("*DEFINE_CURVE", 72, 2), lc("*DEFINE_CURVE", 73, 3)
    load = ["*LOAD_NODE_SET", f10(11, 1, 73, 1.0)]
    for what, cards in (("곡선 둘", a + b), ("곡선이 하나 남아도", a + b + c), ("제목이 붙은 곡선", ["*DEFINE_CURVE_TITLE", "t"] + a[1:] + b), ("사이의 주석 · *COMMENT", ["$ c"] + a + ["*COMMENT", "x"] + b), ("인클루드처럼 사이에 낀 *KEYWORD", a + ["*KEYWORD"] + b),
                        ("표 끝의 빈 줄", [""] + a + b)):
        rc, o, _ = run(DECK + tab + cards)
        check("값 둘에 %s — 그대로 옮긴다" % what, run.cls("*DEFINE_TABLE") == "exact" and o.of("*DEFINE_TABLE") == [tab[1:]], (run.why("*DEFINE_TABLE"), o.of("*DEFINE_TABLE")))
    for what, cards, n in (("곡선이 하나다", tab + a, 1), ("곡선이 표 앞에 있다", a + b + tab, 0), ("사이에 다른 카드가 끼었다", tab + a + load + b + c, 1), ("다른 표가 끼었다", tab + a + [tab[0], f10(80), tab[2]] + b, 1), ("빈 카드가 끼었다", tab + a + ["*DEFINE_BOX"] + b, 1), ("둘째 곡선이 비었다", tab + a + ["*DEFINE_CURVE"] + b, 1)):
        rc, o, _ = run(DECK + cards)
        why = run.why("*DEFINE_TABLE")
        check("★값 둘에 %s — 덱 결함으로 말한다" % what, run.cls("*DEFINE_TABLE") == "dropped" and "덱 결함" in why and "값은 2 개인데 바로 뒤따르는 *DEFINE_CURVE 는 %d 개다" % n in why and "*DEFINE_TABLE" not in o.keys() and len(o.of("*DEFINE_TABLE_2D")) == cards.count(tab[0]) - 1, (why, o.keys()))
    rc, o, _ = run(DECK + tab + a + b + tab)
    check("뒤에서 다시 정의해 뺀 표에는 짝을 말하지 않는다", run.cls("*DEFINE_TABLE") == "exact" and "두 번 정의한다" in run.why("*DEFINE_TABLE", 1) and "덱 결함" not in run.why("*DEFINE_TABLE", 1), run.why("*DEFINE_TABLE", 1))
    rc, o, _ = run(DECK + tab[:2] + a)
    check("★값이 없는 표를 빼고 말한다", run.cls("*DEFINE_TABLE") == "dropped" and "표에 값이 없다" in run.why("*DEFINE_TABLE") and "*DEFINE_TABLE" not in o.keys(), run.why("*DEFINE_TABLE"))
    rc, o, _ = run(DECK + a + tab + b + lc("*DEFINE_CURVE", 71, 5) + c)
    check("★표의 곡선 하나를 뺐으면(앞에서 정의한 번호) 짝이 어긋난다고 말한다", run.cls("*DEFINE_TABLE") == "dropped" and "1 개를 옮기지 않아" in run.why("*DEFINE_TABLE"), run.why("*DEFINE_TABLE"))

    # LONG 덱의 강체 벽 — ID 줄은 열 칸 번호 뒤에 글이 붙는다
    wall = lambda i: ["*RIGIDWALL_PLANAR_ID", f10(i) + "w", "%20d" % 11, "".join("%20s" % x for x in (0.0, 0.0, -5.0, 0.0, 0.0, 1.0))]
    rc, o, _ = run(longer(TWO + ["*SET_NODE_LIST", f10(11), f10(1, 2)]) + wall(4) + wall(4), head="*KEYWORD LONG=Y")
    check("LONG 덱에서도 두 번 정의한 강체 벽을 말한다", run.cls("*RIGIDWALL_PLANAR_ID") == "dropped" and "두 번 넘게 정의했다" in run.why("*RIGIDWALL_PLANAR_ID"), run.why("*RIGIDWALL_PLANAR_ID"))


def lost(run):
    print("L 모델에 담지 못한 줄은 파일에도 없다")
    far = ["*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)]
    h = list(range(101, 109))
    keep = el(2, 1, *h)
    shell = ["*PART", "skin", f10(3, 3, 1), "*SECTION_SHELL", f10(3, 2), f10(0.5)]
    beam = ["*PART", "bar", f10(4, 4, 1), "*SECTION_BEAM", f10(4, 1), f10(1.0, 1.0)]
    mass = lambda e, n, m: "%8d%8d%16s%8d" % (e, n, m, 0)
    # 이름 · 키워드 · 딸린 카드 · 뺄 줄 · 남을 줄 · 까닭의 낱말
    for name, kw, extra, bad, good, word in (
            ("PID 가 0 인 솔리드", "*ELEMENT_SOLID", [], [el(3, 0, *h)], [keep], "PID"),
            ("PID 칸이 빈 솔리드", "*ELEMENT_SOLID", [], ["%8d%8s" % (3, "") + el(*h)], [keep], "PID"),
            ("PID 가 음수인 솔리드", "*ELEMENT_SOLID", [], [el(3, -1, *h)], [keep], "PID"),
            ("PID 가 0 인 솔리드(두 줄 꼴)", "*ELEMENT_SOLID", [], [el(3, 0), el(*h[::-1])], [el(2, 1), el(*h)], "PID"),
            ("없는 절점을 쓰는 솔리드", "*ELEMENT_SOLID", [], [el(3, 1, *(h[:7] + [999]))], [keep], "정의되지 않은 절점"),
            ("절점 칸이 빈 솔리드", "*ELEMENT_SOLID", [], [el(3, 1, *h[:3]) + "%8s" % "" + el(*h[4:])], [keep], "빈 요소"),
            ("같은 번호를 두 번 적은 솔리드의 앞 정의", "*ELEMENT_SOLID", [], [el(2, 1, *(h[1:4] + h[:1] + h[5:] + h[4:5]))], [keep], "겹친 요소 번호"),
            ("PID 가 0 인 셸", "*ELEMENT_SHELL", shell, [el(12, 0, *h[:4])], [el(11, 3, *h[:4])], "PID"),
            ("첫 절점이 빈 셸", "*ELEMENT_SHELL", shell, [el(12, 3) + "%8s" % "" + el(*h[1:4])], [el(11, 3, *h[:4])], "빈 요소"),
            ("PID 가 0 인 보", "*ELEMENT_BEAM", beam, [el(22, 0, 101, 102, 104)], [el(21, 4, 101, 102, 104)], "PID"),
            ("없는 방향 절점을 쓰는 보", "*ELEMENT_BEAM", beam, [el(22, 4, 101, 102, 999)], [el(21, 4, 101, 102, 104)], "정의되지 않은"),
            ("없는 절점의 질량", "*ELEMENT_MASS", [], [mass(32, 999, "0.002")], [mass(31, 101, "0.001")], "정의되지 않은"),
            ("질량 칸이 수가 아닌 질량", "*ELEMENT_MASS", [], [mass(32, 102, "2.00e-05       0")], [mass(31, 101, "0.001")], "질량 칸")):
        rc, o, _ = run(BASE + far + extra + [kw] + bad + good)
        got = o.of(kw)[-1] if o and o.of(kw) else None
        n = [(x["items"], x["written"]) for x in run.rep["cards"] if x["keyword"] == kw][-1]
        check("★%s — 옮긴 수에서 뺀다" % name, n == (len(good) + 1 - (len(good[0]) == 16), n[0] - 1), n)
        check("★%s — 그 카드만 빼고 dropped" % name, got == good and rc == 3 and "dropped" in (run.cls(kw), run.cls(kw, 1)) and word in run.why(kw) + run.why(kw, 1), (got, run.why(kw, 0)))
        if kw == "*ELEMENT_MASS":
            rc, o, _ = run(BASE + far + extra + [kw] + bad)
            check("★%s 뿐인 블록 — 블록째 빼고 주석을 남긴다" % name, kw not in o.keys() and [x["written"] for x in run.rep["cards"] if x["keyword"] == kw] == [0] and "$ [export_solver] left out: %s (" % kw in o.raw, o.of(kw))
    # 짧은 줄 — 첫 줄 뒤에 제대로 적은 요소가 오면 그 요소는 지우지 않는다. 두 줄 꼴이면 두 줄 다 지운다
    far2 = ["*NODE"] + [node(i + 201, c[0] + 9, c[1], c[2]) for i, c in enumerate(CUBE)]
    good = [el(2, 1, *h), el(4, 1, *range(201, 209))]
    for name, bad in (("PID 가 빈 짧은 줄", ["%8d" % 3]), ("PID 자리에 실수를 적은 짧은 줄", ["%8d%16s%16s%16s" % (3, "0.0", "0.0", 11.5)]), ("PID 와 절점 둘뿐인 줄", [el(3, 1, 101, 102)]), ("PID 가 빈 두 줄 꼴", ["%8d" % 3, el(*h[::-1])]), ("PID 가 0 인 두 줄 꼴", [el(3, 0), el(*h[::-1])])):
        for order in (0, 1):
            rows = good[:order] + bad + good[order:]
            rc, o, _ = run(BASE + far + far2 + ["*ELEMENT_SOLID"] + rows)
            c = [x for x in run.rep["cards"] if x["keyword"] == "*ELEMENT_SOLID"][-1]
            check("★%s — 앞뒤의 제대로 적은 요소는 남는다(%d 째)" % (name, order + 1), o.of("*ELEMENT_SOLID")[-1] == good and (c["items"], c["written"], c["class"]) == (3, 2, "dropped") and [x["written"] for x in run.rep["cards"] if x["keyword"] == "*ELEMENT_SOLID"] == [1, 2], (o.of("*ELEMENT_SOLID")[-1], c))
    # 옮긴 수는 파일에 있는 수다
    empty = ["*PART", "gone", f10(7, 98, 97), "gone too", f10(8, 98, 97), "kept", f10(9, 1, 1)]
    rc, o, _ = run(BASE + empty[:5])
    check("★요소도 섹션도 없는 파트뿐인 *PART 는 블록째 뺀다", len(o.of("*PART")) == 1 and "$ [export_solver] left out: *PART (" in o.raw and "no part in it could be used" in o.raw, o.of("*PART"))
    for name, cards, kw, n, left in (("요소도 섹션도 없는 파트를 두 번", empty[:3] + ["again", f10(7, 98, 97)] + empty[5:], "*PART", (3, 1), ["kept", f10(9, 1, 1)]), ("요소도 섹션도 없는 파트", empty, "*PART", (3, 1), ["kept", f10(9, 1, 1)]), ("세트가 없는 질량", ["*SET_NODE_LIST", f10(5), f10(1, 2), "*ELEMENT_MASS_NODE_SET", mass(31, 5, "0.001"), mass(32, 6, "0.001")], "*ELEMENT_MASS_NODE_SET", (2, 1), [mass(31, 5, "0.001")]),
                                     ("두 번 적은 절점", ["*NODE", node(201, 9, 9, 9), node(202, 9, 9, 8), node(201, 9, 9, 7)], "*NODE", (3, 2), [node(202, 9, 9, 8), node(201, 9, 9, 7)])):       # 뒤 정의가 이긴 절점은 까닭을 말하고 뺐다 — 다른 대상처럼 approx 다
        rc, o, _ = run(BASE + cards)
        c = [x for x in run.rep["cards"] if x["keyword"] == kw][-1]
        check("★%s — 파일에 남은 것만 옮긴 수로 센다" % name, (c["items"], c["written"]) == n and o.of(kw)[-1] == left and c["class"] == ("approx" if kw == "*NODE" else "dropped") and "가운데" not in " ".join(c["why"]), (c, o.of(kw)[-1]))
    text = "%8d%16s%16.4f%16.4f"
    rc, o, _ = run(BASE + ["*NODE", text % (201, "1.x", 0, 0), node(202, 9, 9, 9)])
    check("★좌표가 수가 아닌 절점 줄 — 그 줄만 뺀다", o.of("*NODE")[1] == [node(202, 9, 9, 9)] and run.cls("*NODE", 1) == "dropped", o.of("*NODE"))
    rc, o, _ = run(BASE + ["*NODE", text % (201, "1.x", 0, 0)])
    check("★못 읽은 줄뿐인 *NODE 는 블록째 뺀다", len(o.of("*NODE")) == 1 and "$ [export_solver] left out: *NODE (" in o.raw, o.of("*NODE"))
    rc, o, _ = run(BASE + ["*NODE", text % (201, "1.5", 2, 3) + "%8s%8s" % ("x", "")])
    r = o.of("*NODE")[1]
    check("★TC 칸이 글자인 절점 — 구속 칸 없이 좌표만 적고 말한다", len(r) == 1 and len(r[0]) == 56 and [float(r[0][:8])] + [float(x) for x in cells(r[0][8:], 16)] == [201, 1.5, 2, 3] and run.cls("*NODE", 1) == "dropped" and "구속을 읽지" in run.why("*NODE", 1), r)
    # 그 절점에 건 줄도 뺀다 — 하중은 starter 가 멈추고(오류 3026) 구속 · 속도는 말없이 지나간다
    for kw, row in (("*LOAD_NODE_POINT", lambda n: f10(n, 3, 3, 1.0)), ("*BOUNDARY_SPC_NODE", lambda n: f10(n, 0, 1, 1, 1)), ("*INITIAL_VELOCITY_NODE", lambda n: f10(n, 0, 0, -5)), ("*BOUNDARY_PRESCRIBED_MOTION_NODE", lambda n: f10(n, 3, 2, 3, 1.5))):
        rc, o, _ = run(BASE + CV + ["*NODE", text % (201, "1.x", 0, 0), kw, row(201), row(3)])
        r = [int(cells(l)[0]) for l in first(o, kw)]
        check("★못 읽은 절점에 건 %s 의 줄 — 빼고 dropped" % kw, r == [3] and run.cls(kw) == "dropped" and "절점 201" in run.why(kw), (r, run.why(kw)))
    # 삼각 셸 — 넷째 칸이 비었거나 0 이거나, 겹친 절점이 셋째 · 넷째가 아니다
    a, b, c = h[:3]
    for name, kw, row, more in (("넷째 칸이 없는", "*ELEMENT_SHELL", el(12, 3, a, b, c), []), ("넷째 칸이 0 인", "*ELEMENT_SHELL", el(12, 3, a, b, c, 0), []), ("뒤의 여덟 칸이 모두 0 인", "*ELEMENT_SHELL", el(12, 3, a, b, c, 0, 0, 0, 0, 0), []),
                                ("첫 절점을 넷째에 되풀이한(중간절점 칸이 0)", "*ELEMENT_SHELL", el(12, 3, a, b, c, a, 0, 0, 0, 0), []), ("넷째 칸이 0 인(두께 카드)", "*ELEMENT_SHELL_THICKNESS", el(12, 3, a, b, c, 0), ["%16.7e" % .4 * 4])):
        rc, o, _ = run(BASE + far + shell + [kw, row] + more)
        r = o.of(kw)[0]
        check("★%s 삼각 셸 — 셋째 절점을 넷째에 적는다" % name, [int(x) for x in cells(r[0], 8)][:6] == [12, 3, a, b, c, c] and r[1:] == more and run.cls(kw) == "exact", (r, run.why(kw)))
    # 2차 요소와 섞인 못 내는 카드
    hexa = [(x, y, z) for x, y, z in CUBE]
    mids = [((hexa[i][0] + hexa[j][0]) / 2, (hexa[i][1] + hexa[j][1]) / 2, (hexa[i][2] + hexa[j][2]) / 2)
            for i, j in ((0, 1), (1, 2), (2, 3), (3, 0), (0, 4), (1, 5), (2, 6), (3, 7), (4, 5), (5, 6), (6, 7), (7, 4))]
    q = ["*NODE"] + [node(301 + i, c[0] + 9, c[1], c[2]) for i, c in enumerate(hexa + mids)]
    n20 = list(range(301, 321))
    rc, o, _ = run(BASE + q + ["*ELEMENT_SOLID_H20", el(6, 0), el(*n20[:10]), el(*n20[10:]), el(5, 1), el(*n20[:10]), el(*n20[10:])])
    r = o.of("*ELEMENT_SOLID")
    check("★20 절점 육면체 블록의 PID 없는 요소 — 남은 요소만 꼭짓점으로 내려 적는다", len(r) == 2 and [[int(x) for x in cells(l, 8)] for l in r[1]] == [[5, 1] + n20[:8]] and "2차 요소 1 개" in run.why("*ELEMENT_SOLID_H20"), (r[1:], run.why("*ELEMENT_SOLID_H20")))


def unread(run):
    """starter 가 읽지 않는 칸 — 칸을 하나씩 바꿔도 안쪽 값(DO_QA 덤프)이 그대로인 것을 쟀다(2026-12-23). 단면적은 starter 목록의 AREA · L1 · L2 다."""
    print("O 읽지 않는 칸")
    bar = lambda ef, one, two, mat=1, sec=(): ["*NODE", node(401, 0, 9, 0), node(402, 10, 9, 0), node(403, 5, 19, 0), "*PART", "bar", f10(4, 4, mat), "*SECTION_BEAM", f10(4, ef, *one), f10(*two)] + list(sec)
    E = "*ELEMENT_BEAM"
    for tail, n in (((), 0), ((0, 0, 0, 0, 2), 0), ((0, 1), 1), ((7, 7, 7, 7), 1), ((0, 0, 4), 1), ((0, 0, 0, 5), 1)):
        rows = [el(41, 4, 401, 402, 403, *tail), el(42, 4, 401, 402, 403)]
        rc, o, _ = run(BASE + bar(1, (1.0, 2), (1.0, 1.0, 1.0, 1.0)) + [E] + rows)
        check("%s보의 끝 풀림 %s — 카드는 그대로, 풀림은 못 옮김" % ("★" if n else "", tail), o.of(E) == [rows] and run.cls(E) == ("dropped" if n else "exact") and (not n or "보 1 개의 끝 풀림" in run.why(E)), run.why(E))
    # 좌표계 위의 좌표계 · 벡터 — 바탕은 원점 (1, 2, 3) · x' = +y · y' = -x
    base = ["*DEFINE_COORDINATE_SYSTEM", f10(7, 1.0, 2.0, 3.0, 1.0, 3.0, 3.0), f10(0.0, 2.0, 3.0)]
    over = lambda i, c: ["*DEFINE_COORDINATE_SYSTEM", f10(i, 1.0, 0.0, 0.0, 2.0, 0.0, 0.0, c), f10(1.0, 1.0, 0.0)]
    nums = lambda rows: [[float(x or 0) for x in cells(l)] for l in rows]
    push = ["*LOAD_NODE_POINT", f10(5, 1, 3, 1.0, 8), f10(6, 1, 3, 1.0)]
    CS, DV = "*DEFINE_COORDINATE_SYSTEM", "*DEFINE_VECTOR"
    for order in (0, 1):
        rc, o, _ = run(BASE + CV + (base + over(8, 7) if order else over(8, 7) + base) + push)
        got = nums(o.of(CS)[order])
        check("★CIDL — 바탕 좌표계의 점을 전역 좌표로 적는다(바탕이 %s)" % ("앞" if order else "뒤"), got == [[8, 1, 3, 3, 1, 4, 3, 0], [0, 3, 3]] and run.cls(CS, order) == "exact" and o.of(push[0]) == [push[1:]], (got, run.why(CS, order)))
    rc, o, _ = run(BASE + CV + base + over(9, 7) + over(8, 9) + push)
    check("★CIDL 이 두 겹이면 두 겹 다 푼다", nums(o.of(CS)[2]) == [[8, 1, 4, 3, 1, 5, 3, 0], [0, 4, 3]], o.of(CS))
    rc, o, _ = run(BASE + CV + base + [DV, f10(5, 0.0, 0.0, 0.0, 3.0, 4.0, 0.0, 7)] + ["*BOUNDARY_PRESCRIBED_MOTION_NODE", f10(5, 4, 2, 3, 1.0, 5)])
    check("★*DEFINE_VECTOR 의 CID — 두 점을 전역 좌표로 적는다", nums(o.of(DV)[0]) == [[5, 1, 2, 3, -3, 5, 3, 0]] and run.cls(DV) == "exact", (o.of(DV), run.why(DV)))
    turning = ["*DEFINE_COORDINATE_VECTOR", f10(7, 1.0, 1.0, 0.0, -1.0, 1.0, 0.0, 1)]
    for name, cards, why in (("덱에 없다", [], "좌표계 7 이 덱에 없다"), ("절점을 따라 돈다", turning, "절점을 따라 도는"), ("서로를 바탕으로 둔다", over(7, 8), "돌고 돈다")):
        rc, o, _ = run(BASE + CV + cards + over(8, 7) + push)
        i = [c["keyword"] for c in run.rep["cards"]].count(CS) - 1
        check("★CIDL 이 %s — 그 좌표계와 그것을 쓰는 하중 줄을 뺀다" % name, CS not in o.keys() and run.cls(CS, i) == "dropped" and why in run.why(CS, i) and o.of(push[0]) == [push[2:]] and "좌표계 8" in run.why(push[0]), (o.keys(), run.why(CS, i), run.why(push[0])))
    for name, cards in (("자기를", over(8, 8)), ("서로를", over(7, 8) + over(8, 7)), ("없는 것을 거쳐", over(7, 99) + over(8, 7))):
        rc, o, _ = run(BASE + CV + cards + push)
        w = run.why(CS, len(cards) // 3 - 1)
        check("★CIDL 이 %s 바탕으로 둔다 — 까닭은 한 번만 말한다" % name, w.count("쓸 수 없다") == 1 and ("좌표계 99 이 덱에 없다" if name.startswith("없는") else "돌고 돈다") in w, w[:300])
    CVEC = turning[0]
    rc, o, _ = run(BASE + turning)
    check("★*DEFINE_COORDINATE_VECTOR 의 NID 를 말한다", run.cls(CVEC) == "approx" and "NID" in run.why(CVEC) and o.of(CVEC) == [turning[1:]], run.why(CVEC))
    # 벽 — 용접(FRIC 2 · 3)과 한 블록에 여럿
    W = "*RIGIDWALL_PLANAR"
    face = lambda z, *more: f10(0.0, 0.0, z, 0.0, 0.0, 1.0, *more)
    for fric, cls in ((0.3, "exact"), (1.0, "exact"), (2.0, "dropped"), (3.0, "dropped")):
        for rows in ([f10(0), face(-5.0, fric)], [f10(0), face(-9.0, 0.1), f10(0), face(-5.0, fric)]):
            rc, o, _ = run(BASE + [W] + rows)
            check("%s벽 %d 개의 끝 벽 FRIC %g — %s" % ("★" if fric > 1 else "", len(rows) // 2, fric, cls), o.of(W) == [rows] and run.cls(W) == cls and (cls == "exact" or "FRIC %d" % fric in run.why(W) and "용접" in run.why(W)), run.why(W))
    lost = f10(0, 0, 0, 1.0, 0.5, 0.6)
    for kw, idl, more in ((W, [], []), (W + "_ID", [f10(4) + "w"], []), (W + "_FINITE", [], [f10(1.0, 0.0, 0.0, 5.0, 5.0)]), (W + "_ORTHO", [], [f10(0.1, 0.2), f10(0, 0, 1.0)])):
        one = lambda card1, z: idl + [card1, face(z)] + more
        rc, o, _ = run(BASE + [kw] + one(f10(0), -5.0) + one(lost, -9.0))
        check("★%s — 둘째 벽의 읽지 않는 칸도 말한다" % kw, all(w in run.why(kw) for w in ("OFFSET 1", "BIRTH 0.5", "DEATH 0.6")), run.why(kw))
    two = ["*SET_NODE_LIST", f10(11), f10(1, 2)]
    rc, o, _ = run(BASE + two + [W + "_ID", f10(4) + "a", f10(99), face(-5.0), f10(5) + "b", f10(11), face(-9.0)])
    check("★둘 가운데 세트가 없는 벽만 ID 줄째 뺀다", o.of(W + "_ID") == [[f10(5) + "b", f10(11), face(-9.0)]] and "세트 99" in run.why(W + "_ID") and run.cls(W + "_ID") == "dropped", (o.of(W + "_ID"), run.why(W + "_ID")))
    rc, o, _ = run(BASE + [W + "_ID", f10(4) + "a", f10(0), face(-5.0), f10(5) + "b", f10(0), face(-9.0), W + "_ID", f10(5) + "c", f10(0), face(-7.0)])
    check("한 블록의 둘째 벽과 번호가 겹친 벽을 말한다", "강체 벽 5" in run.why(W + "_ID", 1), (run.why(W + "_ID"), run.why(W + "_ID", 1)))
    box = ["*DEFINE_BOX", f10(9, -1.0, 0.5, -1.0, 9.0, -1.0, 9.0), "*DEFINE_BOX", f10(8, 90.0, 91.0, 0.0, 1.0, 0.0, 1.0)]
    rc, o, _ = run(BASE + box + [W, f10(0), face(-5.0), f10(0, 0, 9), face(-9.0), f10(0, 0, 8), face(-7.0)])
    rows = o.of(W)[0]
    sid = int(cells(rows[2])[0]) if len(rows) == 4 else 0
    check("★둘째 벽의 BOXID 도 절점 세트로 적고, 빈 상자의 셋째 벽은 뺀다", len(rows) == 4 and rows[0] == f10(0) and sid and cells(rows[2])[2] == "0" and sets(o, "*SET_NODE_LIST").get(sid) == {1, 4, 5, 8} and "상자 8 안에" in run.why(W), (rows, sets(o, "*SET_NODE_LIST"), run.why(W)))
    rc, o, _ = run(BASE + ["*RIGIDWALL_GEOMETRIC_CYLINDER", f10(0), face(-5.0), f10(2.0, 9.0, 2), f10(1.0, 2.0), f10(1.0, 2.0), f10(0, 0, 0, 0.5), face(-9.0), f10(3.0)])
    check("★원기둥 벽의 덧줄(NSEGS)을 건너 둘째 벽의 칸을 본다", "BIRTH 0.5" in run.why("*RIGIDWALL_GEOMETRIC_CYLINDER") and "LENCYL" in run.why("*RIGIDWALL_GEOMETRIC_CYLINDER"), run.why("*RIGIDWALL_GEOMETRIC_CYLINDER"))
    # 보 단면
    SB = "*SECTION_BEAM"
    for name, ef, one, two_, want in (("네모 1 × 3", 1, (1.0, 2), (1.0, 1.0, 3.0, 3.0), (1, 3)), ("ELFORM 4 의 네모", 4, (1.0, 2), (2.0, 2.0, 0.5, 0.5), (2, 0.5)), ("끝 칸이 빈 네모", 0, (1.0, 2), (1.0, 0, 3.0, 0), (1, 3)),
                                      ("양 끝이 다른 네모", 1, (1.0, 2), (1.0, 3.0, 4.0, 6.0), (2, 5)), ("사용자 적분 규칙", 1, (1.0, -5), (1.0, 1.0, 3.0, 3.0), (1, 3)), ("모양이 사용자 규칙", 1, (1.0, 2, 2.0), (1.0, 1.0, 3.0, 3.0), (1, 3))):
        rc, o, _ = run(BASE + bar(ef, one, two_))
        head, dims = [[float(x or 0) for x in cells(l)] + [0] * 6 for l in o.of(SB)[0]]
        user = "사용자" in name
        check("★보 단면 %s — starter 가 두 변으로 읽는 TS1 · TS2 에 s · t 두께가 있다" % name, tuple(dims[:2]) == want and head[1] == ef and run.cls(SB) == ("dropped" if user else "approx") and (not user or (head[3], head[4]) == (2, 0)) and
              ("평균" in run.why(SB)) == (name == "양 끝이 다른 네모") and "5/6" in run.why(SB), (o.of(SB), run.why(SB)))
    rc, o, _ = run(BASE + bar(1, (1.0, 2), (1.0, 1.0)))
    check("t 방향 두께가 빈 보 — 정사각형이 된다고 말한다", o.of(SB) == [[f10(4, 1, 1.0, 2), f10(1.0, 1.0)]] and "정사각형" in run.why(SB), run.why(SB))
    a, i = 3.141592653589793 / 4 * (16 - 9), 3.141592653589793 / 64 * (256 - 81)
    kin, lpm = ["*MAT_PLASTIC_KINEMATIC", f10(5, "7.85E-09", "2.10E+05", 0.3, 300.0, 1000.0, 1.0)], ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(5, "7.85E-09", "2.10E+05", 0.3, 300.0)]
    for name, mat, cards in (("탄성", 1, []), ("이동 경화", 5, kin)):
        rc, o, _ = run(BASE + bar(1, (1.0, 2, 1.0), (4.0, 4.0, 3.0, 3.0, 1.0), mat, cards))
        head, dims = [[float(x or 0) for x in cells(l)] + [0] * 6 for l in o.of(SB)[0]]
        check("★%s 재질의 원형 관 — 단면값으로 적은 ELFORM 2 보" % name, head[1] == 2 and all(abs(x - y) < 1e-4 * y for x, y in zip(dims, (a, i, i, 2 * i))) and dims[4:6] == [0, 0] and run.cls(SB) == "approx" and "NSLOC" in run.why(SB), (o.of(SB), run.why(SB)))
    rc, o, _ = run(BASE + bar(1, (1.0, 2, 1.0), (4.0, 4.0, 3.0, 3.0), 5, lpm))
    check("★곡선 항복을 쓸 수 있는 재질의 원형 관 — 속이 찬 봉이 된다고 말하고 dropped", cells(o.of(SB)[0][0])[1] == "1" and run.cls(SB) == "dropped" and "속이 찬 봉" in run.why(SB) and "2.29" in run.why(SB), run.why(SB))
    for name, ef, inner in (("안지름이 바깥지름과 같은", 1, 4.0), ("안지름이 더 큰", 1, 5.0), ("안지름이 바깥지름과 같은 점용접", 9, 4.0)):
        rc, o, _ = run(BASE + bar(ef, (1.0, 2, 1.0), (4.0, 4.0, inner, inner)))
        check("★%s 관 — 단면적 0 을 적지 않고 그대로 두며 말한다" % name, o.of(SB)[0][1] == f10(4.0, 4.0, inner, inner) and cells(o.of(SB)[0][0])[1] == "1" and run.cls(SB) == "dropped" and "단면적이 0" in run.why(SB) and "inf" not in run.why(SB), (o.of(SB), run.why(SB)))
    rc, o, _ = run(BASE + bar(1, (1.0, 2, 1.0), (4.0, 4.0), 5, lpm))
    check("속이 찬 원형 보는 그대로", o.of(SB) == [[f10(4, 1, 1.0, 2, 1.0), f10(4.0, 4.0)]] and run.cls(SB) == "approx" and "봉" not in run.why(SB), run.why(SB))
    for ef, one, two_, say, quiet in ((1, (1.0, 2, 0, 0, 5.0), (1.0, 1.0, 1.0, 1.0, 1.0, -1.0), ("NSM", "NSLOC 1", "NTLOC -1"), ("SA", "STRESS")), (2, (1.0, 2, 0, 1, 5.0), (1.0, 0.1, 0.2, 0.3, 0.8, 0.05), ("NSM", "SA 0.8", "IST 0.05"), ("NSLOC", "SCOOR")),
                                      (3, (1.0, 2), (1.0, 0.5, 5.0), ("RAMPT 0.5", "STRESS"), ("NSM",)), (6, (1.0, 2, 0, 0, 5.0), (1.0, 0.1, 0, 0.5, 0.3, 1.0, 1.0, 1.0), ("OFFSET 0.3", "RRCON", "SRCON", "TRCON"), ("NSM", "SA"))):
        rc, o, _ = run(BASE + bar(ef, one, two_))
        why = run.why(SB)
        check("★ELFORM %d 보 — 읽지 않는 칸을 제 이름으로 말한다" % ef, run.cls(SB) == "approx" and all(w in why for w in say) and not any(w + " " in why or w + "(" in why for w in quiet), why)
    for v, says in ((3.0, True), (-1.0, True), (14.0, True), (2.0, False), (-2.0, False), (0.0, False)):
        rc, o, _ = run(BASE + bar(6, (1.0, 2, 0, v), (1.0, 0.1, 0, 0.5)))
        check("%s이산 보의 SCOOR %g — %s" % ("★" if says else "", v, "starter 가 0 으로 읽는다고 말한다" if says else "말하지 않는다"), ("SCOOR" in run.why(SB)) == says and (not says or "SCOOR %g" % v in run.why(SB)), run.why(SB))
    rc, o, _ = run(BASE + ["*NODE", node(401, 0, 9, 0), "*PART", "bar", f10(4, 4, 1), SB, f10(4, 2, 1.0, 2), "SECTION_08" + f10(2.0, 3.0, 4.0, 5.0, 6.0)])
    check("꼴 이름(STYPE)으로 적은 보 단면은 칸의 뜻이 다르다", "SA" not in run.why(SB) and "IST" not in run.why(SB), run.why(SB))
    # 재질 · 감쇠
    rc, o, _ = run(BASE + ["*MAT_ELASTIC", f10(5, "7.85E-09", "2.10E+05", 0.3, 0.1, 0.2)])
    check("★*MAT_ELASTIC 의 DA · DB 를 말한다", run.cls("*MAT_ELASTIC", 1) == "approx" and "DA" in run.why("*MAT_ELASTIC", 1) and "DB" in run.why("*MAT_ELASTIC", 1) and run.cls("*MAT_ELASTIC") == "exact", run.why("*MAT_ELASTIC", 1))
    rc, o, _ = run(BASE + ["*SET_PART_LIST", f10(3), f10(1), "*DAMPING_FREQUENCY_RANGE", f10(0.01, 1.0, 100.0, 3, 0, 2)])
    check("★*DAMPING_FREQUENCY_RANGE 의 PIDREL 을 말한다", run.cls("*DAMPING_FREQUENCY_RANGE") == "approx" and "PIDREL" in run.why("*DAMPING_FREQUENCY_RANGE"), run.why("*DAMPING_FREQUENCY_RANGE"))
    P = "*MAT_PIECEWISE_LINEAR_PLASTICITY"
    for name, rows, cls in (("LCSS 도 EPS 표도 없다", [f10(0, 0, 0, 3)], "dropped"), ("LCSS 가 있다", [f10(0, 0, 3, 3)], "approx"), ("EPS 표가 있다", [f10(0, 0, 0, 3), f10(0, 0.1, 0.2), f10(300.0, 400.0, 450.0)], "approx")):
        rc, o, _ = run(BASE + CV + ["*NODE", node(401, 9, 9, 9), P, lpm[1]] + rows)
        check("%sLCSR — %s" % ("★" if cls == "dropped" else "", name), run.cls(P) == cls and ("LCSR 3" in run.why(P)) == (cls == "dropped"), run.why(P))


def named(run):
    """이름 · 세트 · 출력 요청 — starter 로 하나씩 쟀다(2026-12-23). 세트의 멤버 수는 DO_QA 덤프의 GRNOD_NB_NODE · SURFACE_NB_SEG 다."""
    print("P 세트의 글자 · 합치는 세트 · 출력 요청")
    SPC = ["*BOUNDARY_SPC_SET", f10(9, 0, 1, 1, 1)]
    G = "*SET_NODE_GENERAL"
    for name, w, head in (("10 칸", 10, "*KEYWORD"), ("20 칸", 20, "*KEYWORD LONG=Y")):
        wide = lambda *v: "".join("%*s" % (w, x) for x in v)
        body = [node(i + 1, *c) for i, c in enumerate(CUBE)] if w == 10 else ["%20d%20.7e%20.7e%20.7e" % (i + 1, *c) for i, c in enumerate(CUBE)]
        deck = BASE if w == 10 else ["*NODE"] + body + ["*ELEMENT_SOLID", wide(1, 1), wide(*range(1, 9)), "*PART", "block", wide(1, 1, 1), "*SECTION_SOLID", wide(1, 1), "*MAT_ELASTIC", wide(1, "7.85E-09", "2.10E+05", 0.3), "*CONTROL_TERMINATION", wide(1.0)]
        for cell in ("%*s" % (w, "NODE"), "  NODE".ljust(w), "node".ljust(w), "%*s" % (w, "Node")):
            rc, o, _ = run(deck + [G, wide(9), cell + wide(1, 2, 3)] + [SPC[0], wide(9, 0, 1, 1, 1)], head)
            got = o.of(G)[0] if o and o.of(G) else []
            check("★%s — 옵션 이름 「%s」 를 칸의 왼쪽 끝에 대문자로" % (name, cell), got == [wide(9), "NODE".ljust(w) + wide(1, 2, 3)] and run.cls(G) == "exact", (got, run.why(G)))
    rc, o, _ = run(BASE + [G, f10(9), "ALL", "    DNODE " + f10(1, 2)] + SPC)
    check("이름만 있는 줄은 그대로 · 빼는 이름도 왼쪽으로", o.of(G) == [[f10(9), "ALL", "DNODE     " + f10(1, 2)]], o.of(G))
    rc, o, _ = run(BASE + [G, "9", "node,1,2,3"] + SPC)
    check("쉼표로 적은 이름도 대문자로", [cells(l) for l in o.of(G)[0]] == [["9"], ["NODE", "1", "2", "3"]], o.of(G))
    # 합치는 세트
    two = lambda kw, a, b, kw2=None: [kw] + a + [kw2 or kw] + b
    LC, L_ = "*SET_NODE_LIST_COLLECT", "*SET_NODE_LIST"
    rc, o, _ = run(BASE + two(LC, [f10(9), f10(1, 2)], [f10(9), f10(3, 4)]) + SPC)
    check("★같은 이름의 _COLLECT 둘 — 그대로 두고(starter 가 합친다) 겹친 정의라고 하지 않는다", o.of(LC) == [[f10(9), f10(1, 2)], [f10(9), f10(3, 4)]] and [run.cls(LC, i) for i in (0, 1)] == ["exact"] * 2, run.why(LC))
    for name, cards in (("이름이 다르다", two(LC, [f10(9), f10(1, 2)], [f10(9), f10(3, 4)], "*SET_NODE_LIST_GENERATE_COLLECT")), ("제목이 하나만 있다", two(LC, [f10(9), f10(1, 2)], ["b", f10(9), f10(3, 4)], LC + "_TITLE"))):
        rc, o, _ = run(BASE + cards + SPC)
        check("★_COLLECT 둘의 %s — starter 는 하나만 읽으므로 한 목록으로" % name, sets(o, L_).get(9) == {1, 2, 3, 4} and not [k for k in o.keys() if "COLLECT" in k] and run.cls(LC) == "exact", (o.keys(), run.why(LC)))
    SC = "*SET_SEGMENT_COLLECT"
    press = ["*LOAD_SEGMENT_SET", f10(9, 3, 1.0)]
    rc, o, _ = run(BASE + CV + two(SC, [f10(9), f10(1, 2, 3, 4)], [f10(9), f10(5, 6, 7, 8)]) + press)
    check("★세그먼트 세트의 _COLLECT 둘 — starter 는 첫 카드만 읽으므로 한 목록으로", [cells(l)[:4] for l in (o.of("*SET_SEGMENT") or [[]])[0][1:]] == [["1", "2", "3", "4"], ["5", "6", "7", "8"]] and run.cls(SC) == "exact", (o.keys(), run.why(SC)))
    rc, o, _ = run(BASE + CV + [SC, f10(9), f10(1, 2, 3, 4)] + press)
    check("하나뿐인 세그먼트 _COLLECT 는 그대로", o.of(SC) == [[f10(9), f10(1, 2, 3, 4)]] and run.cls(SC) == "exact", o.keys())
    for name, a, b in (("둘 다 없다", L_, L_), ("하나만 있다", LC, L_)):
        rc, o, _ = run(BASE + two(a, [f10(9), f10(1, 2)], [f10(9), f10(3, 4)], b) + SPC)
        check("_COLLECT 가 %s — 두 번 정의한 덱이라고 말한다" % name, run.cls(a) == "dropped" and "두 번 넘게 정의했다" in run.why(a) and "덱 결함" in run.why(a), run.why(a))
    PG = "*SET_PART_LIST_GENERATE"
    rc, o, _ = run(BASE + two(PG, [f10(9), f10(1, 1)], [f10(9), f10(1, 1)]) + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(9, 0, 2), f10(0.1), f10(0.0)])
    check("★푼 목록으로 합쳐 적는 세트도 _COLLECT 없이 겹치면 말한다", "_COLLECT 없이" in run.why(PG) and run.cls(PG) != "exact", run.why(PG))
    # 보간 구속의 INID — ITYP 1 이면 절점 세트(Vol_I 54080)
    CI = "*CONSTRAINED_INTERPOLATION"
    free = ["*NODE", node(60, 9, 9, 9)]
    rc, o, _ = run(BASE + free + [L_, f10(77), f10(1, 2, 3, 4), CI, f10(1, 60, 123456, 0, 1), f10(77, 123, 1.0)])
    check("★ITYP 1 의 INID 는 절점 세트다 — 카드를 남긴다", o.of(CI) == [[f10(1, 60, 123456, 0, 1), f10(77, 123, 1.0)]] and run.cls(CI) == "exact", (o.keys(), run.why(CI)))
    rc, o, _ = run(BASE + free + [CI, f10(1, 60, 123456, 0, 1), f10(4, 123, 1.0)])
    check("★ITYP 1 인데 그 번호의 세트가 없다 — 절점 4 가 있어도 뺀다", CI not in o.keys() and run.cls(CI) == "dropped" and "세트 4 이 덱에 없다" in run.why(CI), (o.keys(), run.why(CI)))
    rc, o, _ = run(BASE + free + [CI, f10(1, 60, 123456), f10(77, 123, 1.0)])
    check("ITYP 0 의 INID 는 절점이다", CI not in o.keys() and "절점 77" in run.why(CI), run.why(CI))
    # 출력 요청
    CSS, CSP, HN, HS = "*DATABASE_CROSS_SECTION_SET", "*DATABASE_CROSS_SECTION_PLANE", "*DATABASE_HISTORY_NODE", "*DATABASE_HISTORY_SOLID"
    keep = {CSS: [f10(9, 8)], CSS + "_ID": [f10(2) + "cut", f10(9, 8)], CSP: [f10(0, 0.0, 0.0, 0.5, 0.0, 0.0, 1.0), f10(1.0, 0.0, 0.5, 1.0, 1.0)],
            CSP + "_ID": [f10(3) + "cut", f10(0, 0.0, 0.0, 0.5, 0.0, 0.0, 1.0), f10(1.0, 0.0, 0.5, 1.0, 1.0)], HN: [f10(1, 2)], HN + "_ID": [f10(1) + "corner"], HS: [f10(1)], HS + "_ID": [f10(1) + "block"]}
    rc, o, _ = run(BASE + [L_, f10(9), f10(1, 2, 3, 4), "*SET_SOLID", f10(8), f10(1)] + [l for k, v in keep.items() for l in [k] + v])
    for k, v in keep.items():
        check("%s%s — starter 가 읽으므로 그대로 둔다" % ("" if k == HN else "★", k), o.of(k) == [v] and run.cls(k) == "ignored" and "그대로 두었다" in run.why(k), (o.of(k), run.why(k)))
    for k in ("*DATABASE_EXTENT_INTFOR", "*DATABASE_CURVOUT", "*DATABASE_HISTORY_SOLID_SET"):
        rc, o, _ = run(BASE + [k, f10(1)])
        check("★%s — 뺐고, 보고도 뺐다고 한다" % k, k not in o.keys() and run.cls(k) == "ignored" and "뺐다" in run.why(k) and "그대로 두었다" not in run.why(k), run.why(k))
    for k, rows, want in ((HN, [f10(1, 99, 2), f10(98)], [f10(1, 0, 2)]), (HN + "_ID", [f10(99) + "a", f10(2) + "b"], [f10(2) + "b"]), (HS, [f10(99, 1)], [f10(0, 1)]), (HN, [f10(99)], None), (HS + "_ID", [f10(7) + "a"], None)):
        rc, o, _ = run(BASE + [k] + rows)
        check("★%s 의 없는 번호를 지운다(그대로면 오류 78 · 69) — %s" % (k, rows[0].split()), o.of(k) == ([want] if want else []) and run.cls(k) == "ignored" and "낸 파일에 없는" in run.why(k) and ("뺐다" in run.why(k)) == (not want), (o.of(k), run.why(k)))
    HNS, GN_ = HN + "_SET", "*SET_NODE_GENERAL"
    lst = lambda i, *v: [L_, f10(i), f10(*v)]
    gen = lambda i, *v: [GN_, f10(i), f10("NODE", *v)]
    for name, lines, row, want in (("다 있는 세트는 그대로다", lst(9, 1, 2), (9,), [(1, 2)]), ("다 있는 _GENERAL 세트는 그대로다", gen(9, 1, 2), (9,), [(1, 2)]), ("★하나가 없는 세트", lst(9, 1, 99, 2), (9,), [(1, 2)]),
                                   ("★하나가 없는 _GENERAL 세트", gen(9, 1, 99, 2), (9,), [(1, 2)]), ("★다 없는 세트", lst(9, 98, 99), (9,), None), ("★둘 가운데 하나가 다 없는 세트", lst(8, 98, 99) + lst(9, 3, 4), (8, 9), [(3, 4)])):
        rc, o, _ = run(BASE + lines + [HNS, f10(*row)])
        made = {whole(cells(b[k])[0]): tuple(whole(x) for r in b[k + 1:] for x in cells(r) if x.strip().isdigit()) for kw, k in ((L_, 0), (L_ + "_TITLE", 1), (GN_, 0)) for b in o.of(kw)}
        got = [made.get(whole(x)) for x in cells(o.of(HNS)[0][0]) if whole(x)] if HNS in o.keys() else None
        gone = name.startswith("★")
        check("%s — 출력 절점 세트의 없는 절점을 뺀다(그대로면 starter 가 멈춘다 — 오류 78)" % name if gone else name, got == want and run.cls(HNS) == "ignored" and ("낸 파일에 없는 절점 9" in run.why(HNS)) == gone and
              ("뺐다" in run.why(HNS)) == (want is None), (got, run.why(HNS), o.of(HNS)))
    rc, o, _ = run(BASE + [HN + "_ID", f10(1, 77)])
    check("이름이 붙는 출력 절점 — 번호 뒤의 77 은 이름이다", o.of(HN + "_ID") == [[f10(1, 77)]] and "77" not in run.why(HN + "_ID"), run.why(HN + "_ID"))


def numbers(run):
    """덱이 정수의 끝 번호(2147483647)를 쓰면 새 번호는 그다음이 아니라 비어 있는 번호다 — 넘치면 음수가 되어 starter 가 멈춘다(오류 200023, 검토 F-13)."""
    print("P2 새 번호")
    top = 2147483647
    ids = lambda o, *kws: [whole(cells(b[1] if k.endswith("_TITLE") else b[0])[0]) for k, b in (o.blocks if o else []) if b and k.startswith(kws)]
    curve = lambda i, end: ["*DEFINE_CURVE", f10(i), "%20g%20g" % (0, 1), "%20g%20g" % (end, 1)]
    skin = ["*ELEMENT_SHELL", el(11, 7, 1, 2, 3, 4)]
    comp = lambda m: skin + ["*PART_COMPOSITE", "lam", f10(7, 2), f10(m, 0.1, 0.0, 0, m, 0.2, 45.0, 0), "*MAT_ELASTIC", f10(m, "7.85E-09", 2.1e5, 0.3)]
    vel = lambda i: ["*PART_INERTIA", "r", f10(3, 1, 3), f10(1.0, 2.0, 3.0, 0.7, 1, 0), f10(10.0, 1.0, 0.0, 12.0, 0.0, 14.0), f10(0.0), f10(1.0, 0.0, 0.0, 0.0, 1.0, 0.0), "*MAT_RIGID", f10(3, "7.85E-09", 2.1e5, 0.3), f10(0), f10(0.0), "*NODE"] + [node(301 + k, 9 + c[0], c[1], c[2]) for k, c in enumerate(CUBE)] + \
        ["*ELEMENT_SOLID", el(31, 3, *range(301, 309)), "*DEFINE_COORDINATE_VECTOR", f10(i, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)]
    weld = lambda i: ["*ELEMENT_BEAM", el(11, 7, 1, 2, 3), el(12, 8, 5, 6, 7), "*PART", "bar", f10(7, i, 1), "*PART", "weld", f10(8, i, 9), "*SECTION_BEAM", f10(i, 9, 1.0, 2, 1), f10(0.5), "*MAT_SPOTWELD", f10(9, RO, YM, 0.3, 300.0, 1000.0), f10(0.0)]
    fixed = ["*NODE", node(401, 9, 9, 9, 7, 7)]
    cases = (("세트", ("*SET_NODE",), lambda i: fixed + ["*SET_NODE_LIST", f10(i), f10(1, 2)], ()), ("곡선", ("*DEFINE_CURVE",), lambda i: curve(i, 0.2) + ["*LOAD_NODE_POINT", f10(5, 3, i, 1.0)], ()), ("재질", ("*MAT_",), comp, (1,)),
             ("좌표계", ("*DEFINE_COORDINATE",), vel, ()), ("섹션", ("*SECTION_",), weld, (1,)))
    for name, kws, make, had in cases:
        for n, i in (("끝 번호", top), ("여느 번호", 50)):
            rc, o, _ = run(BASE + make(i))
            got = ids(o, *kws)
            new = [x for x in got if x != i and x not in had]
            check("★%s — 덱의 번호가 %s 여도 새 번호는 쓰이지 않은 양수다" % (name, n), i in got and len(new) == 1 and 0 < new[0] <= top and len(set(got)) == len(got) and (n != "여느 번호" or new == [51]), (rc, got, run.log[-300:]))
    pair = {"*SECTION_DISCRETE": (f10(0, 0), f10(0.0)), "*SECTION_SEATBELT": (), "*SECTION_SPH_ELLIPSE": (f10(0, 1.2, 0.2, 2.0), f10(1.0, 1.0, 1.0)), "*SECTION_SPH": (f10(0, 1.2, 0.2, 2.0),)}
    for kw, rows in pair.items():
        two = [l for i in (51, 52) for l in ([f10(i) + rows[0][10:]] + list(rows[1:]) if rows else [f10(i)])]
        rc, o, _ = run(BASE + weld(50) + [kw] + two)
        new = [x for x in ids(o, "*SECTION_BEAM") if x not in (1, 50)]
        check("★%s 에 겹쳐 적은 둘째 번호도 쓰인 번호다" % kw, new == [53], (rc, new, run.log[-300:]))


def scoped(run):
    """범위를 잃은 중력 · & 뒤를 띄운 글 · 파일에 없는 곡선을 쓰는 재질 — starter 로 쟀다(2026-12-23). 중력은 절점 목록, 표는 TABLE ID 의 값과 곡선이다."""
    print("Q 걸 데를 잃은 카드")
    PARTS, NO = "*LOAD_BODY_PARTS", "걸 파트(*LOAD_BODY_PARTS)를 옮기지 못했다"
    pset = ["*SET_PART_LIST", f10(9), f10(1)]
    loads = {"*LOAD_BODY_X": [f10(3, 1.0)], "*LOAD_BODY_Y": [f10(3, 1.0)], "*LOAD_BODY_Z": [f10(3, 9810.0)], "*LOAD_BODY_VECTOR": [f10(3, 1.0), f10(0.0, 0.0, 1.0)]}
    every = [l for k, v in loads.items() for l in [k] + v]
    for name, cards in (("세트가 덱에 없다", [PARTS, f10(77)]), ("번호가 정의 없는 변수다", [PARTS, f10("&nope")]), ("세트가 정의 없는 변수를 쓴다", ["*SET_PART_LIST", f10(9), f10("&nope"), PARTS, f10(9)]), ("번호가 0 이다", [PARTS, f10(0)])):
        for order in (0, 1):
            rc, o, _ = run(TWO + CV + (cards + every if order else every + cards))
            check("★*LOAD_BODY_PARTS 의 %s — 중력을 적지 않는다(%s)" % (name, "뒤" if order else "앞"), rc == 3 and not [k for k in o.keys() if k.startswith("*LOAD_BODY")] and all(run.cls(k) == "dropped" and NO in run.why(k) for k in loads) and run.cls(PARTS) == "dropped",
                  (o.keys(), [run.why(k) for k in loads], run.why(PARTS)))
    rc, o, _ = run(TWO + CV + pset + every + [PARTS, f10(9)])
    check("세트가 있으면 중력도 범위도 그대로다", all(o.of(k) == [v] and run.cls(k) == "exact" for k, v in loads.items()) and o.of(PARTS) == [[f10(9)]], (o.keys(), run.why(PARTS)))
    rc, o, _ = run(TWO + CV + every + [PARTS])
    check("데이터 줄이 없는 *LOAD_BODY_PARTS 는 범위가 아니다", all(run.cls(k) == "exact" for k in loads), [run.why(k) for k in loads])
    rc, o, _ = run(TWO + CV + pset + ["*SET_PART_LIST", f10(8), f10(2)] + every + [PARTS, f10(9), PARTS, f10(8)])
    check("★*LOAD_BODY_PARTS 가 둘이면 앞의 것만 적는다(starter 는 마지막 것을 읽는다)", [run.cls(PARTS, i) for i in (0, 1)] == ["exact", "dropped"] and "앞의 것을 썼다" in run.why(PARTS, 1) and o.of(PARTS) == [[f10(9)]] and run.cls("*LOAD_BODY_Z") == "exact", run.why(PARTS, 1))
    # & 뒤를 띄운 글 — 이름은 & 바로 뒤에 온다(Vol_I 215243)
    IV, SAY = "*INITIAL_VELOCITY", "& 바로 뒤에 이름이 와야"
    nset = ["*SET_NODE_LIST", f10(11), f10(1, 2)]
    for name, cell in (("한 칸 띄움", "       & v"), ("왼쪽 맞춤", "& v       "), ("빼기", "      -& v"), ("더 띄움", "&        v"), ("& 뿐", "         &")):
        for df in ([], par(("R v", 7.5))):
            rc, o, _ = run(TWO + df + nset + [IV, f10(11), f10(0.0, 0.0) + cell])
            check("★& 뒤를 띄운 글(%s%s) — 읽지 못한 칸이라 말하고 카드를 뺀다" % (name, " · v 의 정의는 있다" if df else ""), rc == 3 and IV not in o.keys() and run.cls(IV) == "dropped" and SAY in run.why(IV) and "& v" in run.why(IV) + " & v" * (name in ("더 띄움", "& 뿐")), (run.cls(IV), run.why(IV)))
    rc, o, _ = run(TWO + nset + [IV, f10(11), f10(0.0, 0.0) + "         &" + f10(9.0)])
    check("다음 칸의 수는 그 변수의 이름이 아니다", run.cls(IV) == "dropped" and SAY in run.why(IV) and "& 9" not in run.why(IV), run.why(IV))
    rc, o, _ = run(TWO + nset + [IV, "11", "0.0,0.0,& v"])
    check("★쉼표 줄의 띄운 &", IV not in o.keys() and SAY in run.why(IV), run.why(IV))
    rc, o, rep = run(["*NODE"] + NODES + SOLID + PART + SEC + ["*MAT_ELASTIC", f10(1, "7.85E-09") + "       & e" + f10(0.3)] + END)
    check("★재질의 E 가 그런 글이면 쓰지 않는다(rc 1)", rc == 1 and o is None and "& e" in rep["error"], rep.get("error"))
    rc, o, rep = run(["*NODE", "%8d%16s%16g%16g" % (1, "& x", 0, 0)] + NODES[1:] + SOLID + PART + SEC + MAT + END)
    check("★절점 줄이 그러면 쓰지 않는다 — 정의가 없다고 하지 않는다", rc == 1 and "& x" in rep["error"] and SAY in rep["error"], rep.get("error"))
    rc, o, _ = run(BASE + ["*SECTION_SOLID_TITLE", "one", f10(8, 1), "steel   & rubber", f10(9, 1), "*PART", "glue & pad", f10(9, 1, 1), "*BOUNDARY_SPC_NODE_ID", f10(1) + "a & b", f10(1, 0, 1)])
    check("제목의 & 는 말하지 않는다", not any("&" in w for c in run.rep["cards"] for w in c["why"]), [c["why"] for c in run.rep["cards"]])
    # 파일에 없는 곡선 · 표를 쓰는 재질
    base = ["*NODE"] + NODES + SOLID + PART + SEC + END
    P24, FOAM, EXPA = "*MAT_PIECEWISE_LINEAR_PLASTICITY", "*MAT_LOW_DENSITY_FOAM", "*MAT_ADD_THERMAL_EXPANSION"
    mat = lambda ss, sr=0: [P24, f10(1, "7.85E-09", "2.10E+05", 0.3, 250.0), f10(0.0, 0.0, ss, sr), f10(0.0), f10(0.0)]
    hard = lambda i, y=250.0: ["*DEFINE_CURVE", f10(i), "%20g%20g" % (0, y), "%20g%20g" % (0.5, 500)]
    t2 = lambda *v, **k: ["*DEFINE_TABLE_2D" + k.get("t", ""), *(["name"] if k.get("t") else []), f10(6)] + ["%20g%20d" % x for x in v]
    for name, cards, said in (("덱에 없는 곡선", [], "덱 결함 — 곡선 6 이 덱에 없다"), ("식으로 준 곡선", ["*DEFINE_CURVE_FUNCTION", f10(6), "300+TIME"], "옮기지 못한 곡선 6"), ("세 겹의 표", ["*DEFINE_TABLE_3D", f10(6), "%20g%20d" % (0, 7), "%20g%20d" % (9, 7)] + hard(7), "옮기지 못한 곡선 6"),
                              ("곡선이 없는 2 차원 표", t2((0, 7), (9, 8)) + hard(7), "옮기지 못한 곡선 6"), ("곡선이 모자란 표", ["*DEFINE_TABLE", f10(6), "%20g" % 0, "%20g" % 9] + hard(7), "옮기지 못한 곡선 6")):
        rc, o, _ = run(base + mat(6) + cards)
        check("★%s을 쓰는 024 — 탄성으로 대신하고 까닭을 말한다(그대로면 오류 2000)" % name, rc == 3 and P24 not in o.keys() and len(o.of("*MAT_ELASTIC")) == 1 and run.cls(P24) == "dropped" and said in run.why(P24) and "탄성 재질" in run.why(P24) and "정의가 덱과" not in run.why(P24),
              (o and o.keys(), run.why(P24)))
        rc, o, rep = run(base + [FOAM, f10(1, "7.85E-09", 2.0, 6), f10(0.0)] + cards)
        check("★%s을 쓰는 폼 — 대신할 푸아송비가 없어 쓰지 않는다(rc 1). 곡선을 말한다" % name, rc == 1 and o is None and "파트 1(" + FOAM in rep["error"] and "곡선 6" in rep["error"], rep.get("error"))
        rc, o, _ = run(BASE + [EXPA, f10(1, 6, 1.0e-5)] + cards)
        check("%s을 쓰는 열팽창은 뺀다" % name, EXPA not in o.keys() and run.cls(EXPA) == "dropped" and "곡선 6" in run.why(EXPA), run.why(EXPA))
    rc, o, _ = run(base + mat(6) + ["*DEFINE_TABLE_2D", f10(6), "%20g%20d" % (0, 7), "%20g%20d" % (9, 8)] + hard(7))
    check("★곡선 8 이 없는 2 차원 표도 뺀다", "*DEFINE_TABLE_2D" not in o.keys() and run.cls("*DEFINE_TABLE_2D") == "dropped" and "곡선 8 이 덱에 없다" in run.why("*DEFINE_TABLE_2D"), run.why("*DEFINE_TABLE_2D"))
    rc, o, _ = run(base + mat(6) + par(("I n", "foo")) + ["*DEFINE_CURVE", f10("&n"), "%20g%20g" % (0, 250), "%20g%20g" % (0.5, 500)])
    check("번호를 풀지 못한 곡선이 있으면 없다고 단정하지 않는다 — 앞처럼 남긴다", P24 in o.keys() and "확인하지 못했다" in run.why(P24), run.why(P24))
    # 2 차원 표 — *DEFINE_TABLE 과 같은 값 · 곡선으로 읽힌다(재 봄)
    for tail in ("", "_TITLE"):
        rows = t2((0, 7), (1000, 8), t=tail)
        rc, o, _ = run(base + mat(6) + rows + hard(7) + hard(8, 300.0))
        check("★*DEFINE_TABLE_2D%s 는 그대로 두고 그것을 쓰는 재질도 그대로다" % tail, o.of(rows[0]) == [rows[1:]] and run.cls(rows[0]) == "exact" and P24 in o.keys(), (o.keys(), run.why(rows[0])))
    for name, cards, kw in (("2 차원 표", t2((5, 7)) + hard(7), "*DEFINE_TABLE_2D"), ("표", ["*DEFINE_TABLE", f10(6), "%20g" % 5] + hard(7), "*DEFINE_TABLE")):
        rc, o, _ = run(base + mat(6) + cards)
        got = [[float(x) for x in cells(l, 20)] for l in (o.of("*DEFINE_TABLE_2D") or [[""]])[0][1:]]
        check("★값이 하나뿐인 %s — 같은 곡선을 한 값 더 적는다(그대로면 오류 778)" % name, len(got) == 2 and got[0] == [5, 7] and got[1][0] > 5 and got[1][1] == 7 and run.cls(kw) == "exact" and "*DEFINE_TABLE" not in o.keys() and P24 in o.keys(), (o.of("*DEFINE_TABLE_2D"), run.why(kw)))
    # 표의 SFA · OFFA — starter 는 재질의 변형률 속도에 걸지 않는다(엔진으로 재 봄). 값에 셈해 넣는다: SFA × (값 + OFFA), 빈 SFA 는 1
    for name, rows, want in (("2 차원 표", ["*DEFINE_TABLE_2D", f10(6, 2.0, 5.0), "%20g%20d" % (0, 7), "%20g%20d" % (100, 8)], [[10, 7], [210, 8]]), ("표", ["*DEFINE_TABLE", f10(6, 2.0, 5.0), "%20g" % 0, "%20g" % 100], [[10], [210]]),
                             ("SFA 가 빈 표", ["*DEFINE_TABLE_2D", f10(6, "", 5.0), "%20g%20d" % (0, 7), "%20g%20d" % (100, 8)], [[5, 7], [105, 8]]), ("쉼표로 적은 표", ["*DEFINE_TABLE_2D", "6,2.0,5.0", "0,7", "100,8"], [[10, 7], [210, 8]]),
                             ("값이 하나인 표", ["*DEFINE_TABLE", f10(6, 2.0, 5.0), "%20g" % 100], [[210, 7], [420, 7]])):
        rc, o, _ = run(base + mat(6) + rows + hard(7) + hard(8))
        got = (o.of("*DEFINE_TABLE") or o.of("*DEFINE_TABLE_2D") or [[f10(0)]])[0]
        check("★표의 SFA · OFFA 를 값에 셈해 넣는다 — %s" % name, [[float(x) for x in cells(l, 20) if x.strip()] for l in got[1:]] == want and [float(x or 0) for x in cells(got[0], 10)[:3]] == [6, 1, 0] and run.cls(rows[0]) == "exact" and "SFA 2. · OFFA 5." in run.why(rows[0]).replace("SFA 1.", "SFA 2."), (got, run.why(rows[0])))
    for name, sfa, offa, value in (("SFA", "&nope", 5.0, 100), ("OFFA", 2.0, "&nope", 100), ("값", 2.0, 5.0, "&nope")):
        rc, o, _ = run(base + mat(6) + UNSOLVED + ["*DEFINE_TABLE_2D", f10(6, sfa, offa), "%20g%20d" % (0, 7), "%20s%20d" % (value, 8)] + hard(7) + hard(8))
        check("★%s 의 변수를 풀지 못한 표 — 값을 건드리지 않고 셈하지 못했다고 말한다" % name, o.of("*DEFINE_TABLE_2D")[0][1:] == ["%20g%20d" % (0, 7), "%20s%20d" % (value, 8)] and run.cls("*DEFINE_TABLE_2D") == "dropped" and
              "표의 SFA · OFFA 를 값에 셈해 넣지 못했다" in run.why("*DEFINE_TABLE_2D"), (o.of("*DEFINE_TABLE_2D"), run.why("*DEFINE_TABLE_2D")))
    rc, o, _ = run(base + mat(6) + ["*DEFINE_TABLE_2D", f10(6, -1.0), "%20g%20d" % (0, 7), "%20g%20d" % (100, 8)] + hard(7) + hard(8))
    check("★SFA 가 음수인 표는 못 옮김으로 말한다", run.cls("*DEFINE_TABLE_2D") == "dropped" and "거꾸로" in run.why("*DEFINE_TABLE_2D"), run.why("*DEFINE_TABLE_2D"))


def options(run):
    """옵션 붙은 *PART(Vol_I *PART Card 3 ~ 11) — starter 는 열두 이름만 받고(그 밖의 차례 · 옵션은 오류 178), 무게중심이 (0, 0, 0)이거나 NODEID 면 강체의 질량이 더해진다(재 봄 2026-12-23)."""
    print("R 옵션 붙은 *PART")
    solid = RIGID3[:RIGID3.index("*PART")]
    rig = RIGID3[RIGID3.index("*PART") + 3:]
    com, tensor, vel = f10(3.0, 4.0, 5.0, "1.0E-05", 0, 0), f10("1.0E-03", 0.0, 0.0, "2.0E-03", 0.0, "3.0E-03"), f10(100.0, 0.0, 0.0, 0.0, 0.0, 2.0)
    base = TWO + solid + rig
    top = lambda o, kw: (o.of(kw) or [[""] * 9])[0]
    part = lambda kw, *cards, mid=3: ["*PART" + kw, "opt", f10(3, 1, mid), *cards]
    con = lambda fs=0.0, optt=0.0, **k: f10(fs, 0.0, 0.0, 0.0, optt, k.get("sft", 0.0), k.get("ssf", 0.0), k.get("c8", 0))
    for kw, cards in (("_INERTIA", [com, tensor, vel]), ("_CONTACT", [con(optt=2.0, sft=1.0, ssf=1.0)]), ("_PRINT", [f10(3)]), ("_REPOSITION", [f10(0, 0, 0)]), ("_INERTIA_CONTACT", [com, tensor, vel, con()]), ("_INERTIA_CONTACT_PRINT", [com, tensor, vel, con(), f10(1)]),
                      ("_REPOSITION_CONTACT_PRINT", [f10(0, 0, 0), con(), f10(1)]), ("_AVERAGED", [])):
        deck = part(kw, *cards)
        rc, o, _ = run(base + deck)
        check("★*PART%s 는 글자 그대로 남긴다" % kw, rc == 3 and o.of("*PART" + kw) == [deck[1:]] and run.cls("*PART" + kw) == ("approx" if kw == "_AVERAGED" else "exact"), (o.of("*PART" + kw), run.cls("*PART" + kw), run.why("*PART" + kw)))
    for kw, cards, to, left in (("_ATTACHMENT_NODES", [f10(11)], "", []), ("_CONTACT_ATTACHMENT_NODES", [con(optt=2.0), f10(11)], "_CONTACT", [con(optt=2.0)]), ("_PRINT_CONTACT", [con(optt=2.0), f10(3)], "_CONTACT_PRINT", [con(optt=2.0), f10(3)]),
                                ("_CONTACT_INERTIA", [com, tensor, vel, con()], "_INERTIA_CONTACT", [com, tensor, vel, con()]), ("_INERTIA_REPOSITION", [com, tensor, vel, f10(0, 0, 0)], "_INERTIA", [com, tensor, vel]), ("_FIELD", [f10(8)], "", [])):
        rc, o, _ = run(base + part(kw, *cards))
        got = [b for b in o.of("*PART" + to) if b[0] == "opt"]
        check("★*PART%s 는 starter 가 받는 이름과 카드로 적는다" % kw, got == [["opt", f10(3, 1, 3), *left]] and "*PART" + kw not in o.keys() and run.cls("*PART" + kw) == ("dropped" if kw == "_FIELD" else "exact"), (o.keys(), got, run.why("*PART" + kw)))
    rc, o, _ = run(base + part("_CONTACT", con(0.3, 2.0, sft=1.5, ssf=0.5, c8=1)))
    check("★접촉 카드의 읽지 않는 칸을 값과 함께 말한다", run.cls("*PART_CONTACT") == "approx" and all(x in run.why("*PART_CONTACT") for x in ("FS 0.3", "SFT 1.5", "SSF 0.5", "CPARM8 1")) and "OPTT 2" not in run.why("*PART_CONTACT"), run.why("*PART_CONTACT"))
    rc, o, _ = run(base + part("_REPOSITION", f10(2, 1, 0)))
    check("★다른 프로그램과의 이음(CMSN)은 못 옮김이다", run.cls("*PART_REPOSITION") == "dropped" and "CMSN 2" in run.why("*PART_REPOSITION"), run.why("*PART_REPOSITION"))
    rc, o, _ = run(base + ["*PART_CONTACT", "opt", f10(3, 1, 3, 0, 0, 0, 1), con()])
    check("옵션이 붙은 카드의 ADPOPT 도 말한다", "ADPOPT 1" in run.why("*PART_CONTACT"), run.why("*PART_CONTACT"))
    # 한 블록에 여럿 — 빈 제목 · 뺄 파트 · 두 번 정의한 파트
    many = ["*PART_CONTACT", "", f10(3, 1, 3), con(optt=1.0), "spare", f10(9, 1, 77), con(optt=2.0), "again", f10(3, 1, 1), con(optt=3.0), "more", f10(4, 1, 1), con(optt=4.0)]
    rc, o, _ = run(base + many)
    check("★한 블록의 여러 벌 — 요소도 재질도 없는 파트와 두 번 정의한 파트만 카드째 뺀다", o.of("*PART_CONTACT") == [[*many[1:4], *many[10:]]], o.of("*PART_CONTACT"))
    # 무게중심 — starter 는 (0, 0, 0)을 「없음」 으로, NODEID 의 절점을 강체 밖으로 읽는다
    inertia = lambda c, *more: part("_INERTIA", c, tensor, vel, *more)
    for name, c, want in (("원점", f10(0.0, 0.0, 0.0, "1.0E-05", 0, 0), None), ("빈 칸", " " * 30 + f10("1.0E-05"), None), ("강체의 절점", f10(0.0, 0.0, 0.0, "1.0E-05", 0, 302), 302), ("밖의 절점", f10(7.0, 7.0, 7.0, "1.0E-05", 0, 101), 101)):
        rc, o, _ = run(base + inertia(c))
        got = cells(top(o, "*PART_INERTIA")[2]) + [""] * 6
        at = [float(x or 0) for x in got[:3]]
        xyz = {**{i + 101: (p[0] + 5, p[1], p[2]) for i, p in enumerate(CUBE)}, **{i + 301: (p[0], p[1] + 5, p[2]) for i, p in enumerate(CUBE)}}.get(want, (0, 0, 0))
        check("★무게중심이 %s — 좌표로 적는다" % name, any(at) and all(abs(a - b) < 1e-9 for a, b in zip(at, xyz)) and got[5] in ("", "0") and float(got[3]) == 1e-5 and run.cls("*PART_INERTIA") == "exact", (got, run.why("*PART_INERTIA")))
    rc, o, _ = run(base + part("_INERTIA", "0.,0.,0.,1.0E-05,0,302", tensor, vel))
    check("★쉼표로 적은 줄도 같다", [float(x) for x in top(o, "*PART_INERTIA")[2].split(",")] == [1, 5, 0, 1e-5, 0, 0] if "," in top(o, "*PART_INERTIA")[2] else [float(x or 0) for x in cells(top(o, "*PART_INERTIA")[2])][:6] == [1, 5, 0, 1e-5, 0, 0], top(o, "*PART_INERTIA"))
    rc, o, _ = run(base + inertia(f10(1.0, 2.0, 3.0, "1.0E-05", 0, 999)))
    check("★없는 절점의 무게중심은 덱 결함이다", run.cls("*PART_INERTIA") == "dropped" and "절점 999" in run.why("*PART_INERTIA"), run.why("*PART_INERTIA"))
    # 관성의 축 — starter 는 CID 만 읽는다
    axes = f10(0.0, 1.0, 0.0, -1.0, 0.0, 0.0, 0)
    rc, o, _ = run(base + inertia(f10(3.0, 4.0, 5.0, "1.0E-05", 1, 0), axes))
    row, vec = cells(top(o, "*PART_INERTIA")[5]) + [""] * 7, o.of("*DEFINE_COORDINATE_VECTOR")
    check("★IRCS 1 의 두 벡터는 좌표계 카드로 적고 CID 로 가리킨다", len(vec) == 1 and cells(vec[0][0])[0] == row[6] and [float(x) for x in cells(vec[0][0])[1:7]] == [0, 1, 0, -1, 0, 0] and run.cls("*PART_INERTIA") == "exact", (row, vec))
    rc, o, _ = run(base + part("_INERTIA_CONTACT", f10(3.0, 4.0, 5.0, "1.0E-05", 1, 0), tensor, vel, axes, con(0.3, 2.0)))
    check("★IRCS 1 이면 옵션 카드가 한 줄 밀린다 — 접촉 칸을 제 줄에서 본다", "FS 0.3" in run.why("*PART_INERTIA_CONTACT") and "DC" not in run.why("*PART_INERTIA_CONTACT"), run.why("*PART_INERTIA_CONTACT"))
    cs = ["*DEFINE_COORDINATE_SYSTEM", f10(7, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0), f10(-1.0, 0.0, 0.0)]
    rc, o, _ = run(base + inertia(f10(3.0, 4.0, 5.0, "1.0E-05", 1, 0), f10(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 7)) + cs)
    check("CID 는 그대로다", cells(top(o, "*PART_INERTIA")[5])[6] == "7" and run.cls("*PART_INERTIA") == "exact" and "*DEFINE_COORDINATE_VECTOR" not in o.keys(), o.of("*PART_INERTIA"))
    for name, c in (("좌표계가 덱에 없다", f10(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 7)), ("두 벡터가 비었다", f10(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0)), ("두 벡터가 나란하다", f10(0.0, 1.0, 0.0, 0.0, 2.0, 0.0, 0))):
        rc, o, _ = run(base + inertia(f10(3.0, 4.0, 5.0, "1.0E-05", 1, 0), c))
        check("★관성의 축 — %s: 전역 축으로 읽힌다고 말한다" % name, run.cls("*PART_INERTIA") == "dropped" and "전역" in run.why("*PART_INERTIA") and (cells(top(o, "*PART_INERTIA")[5]) + [""] * 7)[6] in ("", "0"), run.why("*PART_INERTIA"))
    rc, o, _ = run(base[:base.index("*MAT_RIGID")] + base[base.index("*MAT_RIGID"):] + ["*PART_INERTIA", "soft", f10(4, 1, 1), f10(0.0, 0.0, 0.0, "1.0E-05", 0, 0), tensor, vel] + RIGID3[RIGID3.index("*PART"):RIGID3.index("*PART") + 3])
    check("강체가 아닌 파트의 관성은 건드리지 않는다", top(o, "*PART_INERTIA")[2] == f10(0.0, 0.0, 0.0, "1.0E-05", 0, 0), o.of("*PART_INERTIA"))
    nrb = "*CONSTRAINED_NODAL_RIGID_BODY_INERTIA"
    rc, o, _ = run(base + part("") + ["*SET_NODE_LIST", f10(21), f10(1, 2, 3), nrb, f10(51, 0, 21), f10(0.0, 0.0, 0.0, "1.0E-05", 1, 2), tensor, vel, axes])
    got = cells(top(o, nrb)[1]) + [""] * 6
    check("★절점 강체의 관성도 같다 — 무게중심은 절점 2 의 좌표(축의 두 벡터는 읽힌다)", [float(x) for x in got[:3]] == [float(x) for x in CUBE[1]] and got[5] in ("", "0") and top(o, nrb)[4] == axes and "*DEFINE_COORDINATE_VECTOR" not in o.keys() and run.cls(nrb) == "exact", (o.of(nrb), run.why(nrb)))
    pair = lambda f: ["*CONSTRAINED_RIGID_BODIES", f10(3, 4, f), "*PART", "four", f10(4, 1, 3), "*ELEMENT_SOLID", el(4, 4, *range(101, 109))]
    rc, o, _ = run(base + inertia(com) + pair(1))
    check("★합친 강체의 질량을 더하라는 IFLAG 1 은 읽히지 않는다고 말한다", run.cls("*CONSTRAINED_RIGID_BODIES") == "dropped" and "IFLAG 1" in run.why("*CONSTRAINED_RIGID_BODIES"), run.why("*CONSTRAINED_RIGID_BODIES"))
    rc, o, _ = run(base + part("") + pair(1))
    check("이끄는 파트가 관성을 적지 않았으면 IFLAG 는 뜻이 없다", run.cls("*CONSTRAINED_RIGID_BODIES") == "exact", run.why("*CONSTRAINED_RIGID_BODIES"))
    # 적층 — 받는 이름은 넷(없음 · _LONG · _CONTACT · _TSHELL)이고 두께 셸 적층은 starter 가 늘 멈춘다(오류 760)
    p24 = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(24, "7.85E-09", "2.10E+05", 0.3, 250.0), f10(0), f10(0), f10(0)]
    shell = ["*ELEMENT_SHELL", el(11, 7, 1, 2, 3, 4)]
    long_ = [f10(24, 0.5, 0.0, 0, 5, 0.8), f10(24, 0.7, 90.0, 0, 6, 0.8), f10(24, 0.2, 45.0, 0)]
    head = f10(7, 16, 1.0, 0.0, 0.0, 0, 0, 0)
    comp = lambda kw, *c: BASE + p24 + shell + ["*PART_COMPOSITE" + kw, "lam", head, *c]
    two = [f10(24, 0.5, 0.0, 0, 24, 0.7, 90.0, 0), f10(24, 0.2, 45.0, 0)]
    for kw, c in (("_LONG", long_), ("_CONTACT", [con(optt=2.0)] + two), ("", two)):
        rc, o, _ = run(comp(kw, *c))
        check("★*PART_COMPOSITE%s 는 그대로 남긴다" % kw, o.of("*PART_COMPOSITE" + kw) == [["lam", head, *c]] and run.cls("*PART_COMPOSITE" + kw) == "approx", (o.keys(), run.why("*PART_COMPOSITE" + kw)))
    check("★층의 읽지 않는 칸(SHRFAC)을 말한다", (run(comp("_LONG", *long_)), "SHRFAC 0.8" in run.why("*PART_COMPOSITE_LONG"))[1], run.why("*PART_COMPOSITE_LONG"))
    rc, o, _ = run(BASE + p24 + shell + ["*PART_COMPOSITE", "lam", f10(7, 16, 0.8, 0.0, 0.0, 0, 0, 0), *two])
    check("★적층의 SHRF 를 말한다", "SHRF 0.8" in run.why("*PART_COMPOSITE"), run.why("*PART_COMPOSITE"))
    rc, o, _ = run(comp("_LONG_CONTACT", con(optt=2.0), *long_))
    got = [[float(x) for x in cells(l)] for l in (o.of("*PART_COMPOSITE_CONTACT") or [["", "", ""]])[0][3:]]
    check("★_LONG 과 _CONTACT 가 같이 붙은 적층 — 한 줄에 층 둘인 꼴로 적는다(그대로면 오류 100210)", got == [[24, 0.5, 0, 0, 24, 0.7, 90, 0], [24, 0.2, 45, 0]], (o.keys(), got))
    rc, o, _ = run(BASE + p24 + shell + ["*PART_COMPOSITE", "lam", "OPTCARD   " + f10(103), head, *two])
    check("★OPTCARD 줄은 뺀다(그대로면 오류 100103) — 층 안의 적분 규칙을 말한다", o.of("*PART_COMPOSITE") == [["lam", head, *two]] and "IRPL 103" in run.why("*PART_COMPOSITE"), (o.of("*PART_COMPOSITE"), run.why("*PART_COMPOSITE")))
    rc, o, rep = run(BASE + p24 + ["*ELEMENT_TSHELL", el(11, 7, *range(1, 9)), "*PART_COMPOSITE_TSHELL", "lam", f10(7, 1, 1.0), *two])
    check("★두께 셸 적층을 쓰는 덱은 쓰지 않는다(rc 1) — starter 가 멈춘다", rc == 1 and o is None and "파트 7(*PART_COMPOSITE_TSHELL)" in rep["error"], rep.get("error"))
    rc, o, _ = run(BASE + p24 + ["*PART_COMPOSITE_TSHELL", "lam", f10(7, 1, 1.0), *two])
    check("요소가 없는 두께 셸 적층은 뺀다", rc == 3 and "*PART_COMPOSITE_TSHELL" not in o.keys() and run.cls("*PART_COMPOSITE_TSHELL") == "dropped", run.why("*PART_COMPOSITE_TSHELL"))


def spot_welds(run):
    """두 절점의 점용접 — starter 의 스프링은 무르고 *CONTROL_UNITS 가 없으면 멈춘다. 힘으로 끊어지는 강체로 바꾼 꼴은 당김 · 전단이 200 N 에 닿는 때에 끊어졌다(엔진 2026-12-26)"""
    print("Z4 점용접 · 입자만 있는 덱")
    W, G = "*CONSTRAINED_SPOTWELD", "*CONSTRAINED_GENERALIZED_WELD_SPOT"
    plate = ["*NODE"] + [node(21 + i, x + 3, y, z) for i, (x, y, z) in enumerate(CUBE)] + ["*ELEMENT_SHELL", el(21, 5, 21, 22, 23, 24), el(22, 5, 25, 26, 27, 28), "*PART", "sheets", f10(5, 5, 1), "*SECTION_SHELL", f10(5, 2), f10(1.0, 1.0, 1.0, 1.0)]
    def one(kw, *rows, extra=(), base=None):
        rc, o, _ = run((base or BASE + plate) + list(extra) + [kw] + list(rows))
        sets = {int(c[0].split()[0]): [int(x) for x in c[1].split()] for c in o.of("*SET_NODE_LIST")} if o else {}
        return rc, [(sets.get(int(c[0].split()[0])), [float(x or 0) for x in cells(c[1])[2:6]]) for c in o.of(G)] if o else None, run.cls(kw), run.why(kw), o
    got = one(W, f10(21, 25, 200.0, 100.0, 2.0, 2.0), f10(22, 26, 0.0, 50.0, 2.0, 2.0))
    check("★점용접마다 절점 둘의 세트와 *CONSTRAINED_GENERALIZED_WELD_SPOT 하나", got[1:3] == ([([21, 25], [200.0, 100.0, 2.0, 2.0]), ([22, 26], [0.0, 50.0, 2.0, 2.0])], "exact") and not got[4].of(W), got[:4])
    got = one(W + "_ID", f10(9), f10(21, 25, 0.0, 0.0, 0.0, 0.0, "1.0E+20", "1.0E+20"), f10(10), f10(22, 26))
    check("★_ID — 번호 줄이 벌마다 온다 · 세기가 0 이거나 비면 끊어지지 않는 용접이다", got[1:3] == ([([21, 25], [0.0, 0.0, 2.0, 2.0]), ([22, 26], [0.0, 0.0, 2.0, 2.0])], "exact"), got[:4])
    got = one(W + "_FILTERED_FORCE_ID", f10(9), f10(21, 25, 200.0, 0.0, 2.0), f10(5, "1.0E-05"))
    check("★_FILTERED_FORCE — 셋째 줄까지 한 벌이고 힘을 고르지 않는다고 말한다", got[1:3] == ([([21, 25], [200.0, 0.0, 2.0, 2.0])], "approx") and "FILTERED_FORCE" in got[3], got[:4])
    got = one(W, f10(21, 25, -5, 100.0, 2.0, 3.0, 0.5, 0.2))
    check("★읽히지 않는 것 — 온도 곡선 · 2 가 아닌 지수 · 끊는 시각 · 소성 변형률", got[1:3] == ([([21, 25], [0.0, 100.0, 2.0, 3.0])], "approx") and all(x in got[3] for x in ("SN -5", "M 3", "TF 0.5", "EP 0.2")), got[:4])
    got = one(W, f10(21, 25, 100.0, 0.0))
    check("★세기는 있는데 지수가 비면 2 로 적고 말한다", got[1:3] == ([([21, 25], [100.0, 0.0, 2.0, 2.0])], "approx") and "지수 N 이 비었다" in got[3], got[:4])
    got = one(W, f10(21, 999), f10(22, 26))
    check("★없는 절점의 용접은 빼고 말한다", got[1:3] == ([([22, 26], [0.0, 0.0, 2.0, 2.0])], "dropped") and "절점 999" in got[3], got[:4])
    got = one(W, f10(21, 999))
    check("★옮길 용접이 하나도 없으면 카드를 뺀다", not got[1] and got[2] == "dropped" and not got[4].of(W), got[:4])
    got = one(W, f10(21, 25), f10(25, 26))
    check("★절점 하나를 두 용접이 쥐면 뒤의 것을 뺀다(starter 는 말없이 걸지 않는다)", got[1:3] == ([([21, 25], [0.0, 0.0, 2.0, 2.0])], "dropped") and "절점 25 이 다른 점용접" in got[3], got[:4])
    hard = ["*PART", "r", f10(8, 5, 8), "*MAT_RIGID", f10(8, "7.85E-09", 1000.0, 0.3), f10(0), f10(0), "*ELEMENT_SHELL", el(88, 8, 1, 2, 3, 4)]
    got = one(W, f10(1, 21), extra=hard)
    check("★강체의 절점에 건 용접도 뺀다", not got[1] and got[2] == "dropped" and "절점 1 이 강체" in got[3], got[:4])
    pair = ["*SET_NODE_LIST", f10(3), f10(21, 25)]
    for name, row, want in (("둘 다 빈", f10("", "", "", "", 2, 2), [0.0, 0.0, 2.0, 2.0]), ("SS 만 빈", f10("", "", 200.0), [200.0, 0.0, 0.0, 0.0]), ("다 적은", f10("", "", 200.0, 0.0, 2.0, 2.0), [200.0, 0.0, 2.0, 2.0])):
        got = one(G, f10(3), row, extra=pair)
        raw = cells(got[4].of(G)[0][1])[2:6] if got[1] else []
        check("★일반 용접의 %s 칸 — 0 을 적는다(비면 앞에서 읽은 값을 물려받아 용접이 사라지거나 SS 가 SN 이 된다)" % name, got[1:3] == ([([21, 25], want)], "exact") and all(x.strip() for x in raw), (got[:4], raw))
    got = one(G, f10(4), f10(0.0), extra=hard + ["*SET_NODE_LIST", f10(4), f10(2, 22)])
    check("★강체의 절점을 쥔 일반 용접은 걸리지 않는다고 말한다", got[2] == "dropped" and "걸지 않는다" in got[3], got[:4])
    grid = [(x, y, z) for z in range(2) for y in range(2) for x in range(3)]
    ball = ["*CONTROL_TERMINATION", f10("1.0E-05"), "*NODE"] + [node(i + 1, *p) for i, p in enumerate(grid)] + ["*ELEMENT_SPH"] + [el(i + 1, 1) + "%16s" % "2.7E-09" for i in range(12)] + ["*PART", "q", f10(1, 1, 1), "*MAT_ELASTIC", f10(1, "2.7E-09", 70000.0, 0.3)]
    rc, o, rep = run(ball + ["*SECTION_SPH", f10(1, 1.2, 0.2, 2.0)])
    check("★입자만 있는 덱을 쓴다", rc == 3 and o and len(o.of("*ELEMENT_SPH")[0]) == 12 and run.cls("*ELEMENT_SPH") == "exact", (rc, rep and rep.get("error")))
    rc, o, rep = run(ball + ["*SECTION_SOLID", f10(1, 1)])
    check("입자만 있는데 입자 섹션이 없으면 그렇게 말하고 쓰지 않는다", rc == 1 and not o and "*SECTION_SPH" in str(rep and rep.get("error")), (rc, rep and rep.get("error")))


def weld_nodes(run):
    """점용접이 쥔 절점을 가리키는 다른 카드 — starter 는 용접 절점이 하나라도 든 세트의 구속 · 강제 운동을 말없이 잃는다(고정한 판이 42 mm 날아갔다). 숫자는 OpenRadioss 엔진으로 잰 것(2026-12-26)"""
    print("Z5 점용접 절점의 구속 · 강제 운동 · 초기 속도 · 중력")
    W, G, SS, SN = "*CONSTRAINED_SPOTWELD", "*CONSTRAINED_GENERALIZED_WELD_SPOT", "*BOUNDARY_SPC_SET", "*BOUNDARY_SPC_NODE"
    MS, MN, IV, IG = "*BOUNDARY_PRESCRIBED_MOTION_SET", "*BOUNDARY_PRESCRIBED_MOTION_NODE", "*INITIAL_VELOCITY", "*INITIAL_VELOCITY_GENERATION"
    # 위 판(25 ~ 28)과 아래 판(21 ~ 24) — 21 과 25 를 용접한다
    plate = ["*NODE"] + [node(21 + i, x + 3, y, z) for i, (x, y, z) in enumerate(CUBE)] + ["*ELEMENT_SHELL", el(21, 5, 21, 22, 23, 24), el(22, 6, 25, 26, 27, 28), "*PART", "low", f10(5, 5, 1), "*PART", "up", f10(6, 5, 1),
             "*SECTION_SHELL", f10(5, 2), f10(1.0, 1.0, 1.0, 1.0), "*SET_NODE_LIST", f10(31), f10(21, 22, 23, 24), "*SET_NODE_LIST", f10(32), f10(25, 26, 27, 28), "*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (2, 8)]
    never, pull, shear = f10(21, 25), f10(21, 25, 300.0, 0.0, 2.0, 2.0), f10(21, 25, 300.0, 150.0, 2.0, 2.0)
    native = lambda sn, ss: [G, f10(33), f10(0.0, 0.0, sn, ss, 2.0, 2.0), "*SET_NODE_LIST", f10(33), f10(21, 25)]
    pinned = f10(31, 0, 1, 1, 1, 0, 0, 0)
    def one(kw, card, weld, head="*KEYWORD", w=10, wide=None):
        cards = BASE + plate + ([W, weld] if isinstance(weld, str) else weld) + ([kw] + card if kw else card)
        rc, o, _ = run(wide(cards) if wide else cards, head=head)
        ns = {int(cells(b[0], w)[0]): {int(x) for l in b[1:] for x in cells(l, w) if x and x != "0"} for b in o.of("*SET_NODE_LIST") + [b[1:] for b in o.of("*SET_NODE_LIST_TITLE")]}
        return {k: [([ns[int(cells(l, w)[0])]] if k.endswith("_SET") else [{int(cells(l, w)[0])}]) + [cells(l, w)[1:]] for b in o.of(k) for l in b] for k in (SS, SN, MS, MN)}, o
    say = lambda kw: (run.cls(kw), run.why(kw))
    for name, weld in (("점용접", never), ("일반 용접", native(0.0, 0.0))):
        got, o = one(SS, [pinned], weld)
        check("★세트의 구속 · 끊어지지 않는 %s — 용접 절점을 세트에서 빼고 절점 줄로 적는다" % name, got[SS] == [[{22, 23, 24}, ["0", "1", "1", "1", "0", "0", "0"]]] and got[SN] == [[{21}, ["0", "1", "1", "1", "0", "0", "0"]]], got)
        check("… 붙든 자리가 같으므로 근사가 아니다", run.cls(SS) == "exact" and "점용접" in run.why(SS), say(SS))
    for name, weld in (("점용접", shear), ("일반 용접", native(300.0, 150.0))):
        got, o = one(SS, [pinned], weld)
        check("★세트의 구속 · 전단(SS)으로 끊어지는 %s — 용접의 두 절점 모두에 건다(절점 줄이면 당기는 힘을 전단으로 세어 300 N 용접이 150 N 에 끊어졌다)" % name, sorted(sorted(r[0]) for r in got[SS]) == [[21, 25], [22, 23, 24]] and not got[SN], got)
        check("… 근사로 말한다", run.cls(SS) == "approx" and "끊어지면" in run.why(SS) and "점용접" in run.why(SS), say(SS))
    got, o = one(SS, [pinned], pull)
    check("★당김(SN)으로만 끊어지는 용접 — 절점 줄이고, 끊어지면 구속도 풀린다고 말한다", got[SN] == [[{21}, ["0", "1", "1", "1", "0", "0", "0"]]] and run.cls(SS) == "approx" and "끊어지면" in run.why(SS), (got, say(SS)))
    got, o = one(SS, [f10(34, 0, 0, 1, 0, 1, 0, 1), "*SET_NODE_LIST", f10(34), f10(21, 24, 25, 28)], never)
    check("★대칭면(두 절점이 모두 세트에 있다) — 절점마다 한 줄", got[SS] == [[{24, 28}, ["0", "0", "1", "0", "1", "0", "1"]]] and [r[0] for r in got[SN]] == [{21}, {25}], got)
    got, o = one(SS, [f10(32, 0, 1, 1, 1), f10(31, 0, 1, 1, 1)], shear)
    check("★두 세트가 한 용접을 같은 칸으로 잡아도 용접에는 한 번만 건다", sorted(sorted(r[0]) for r in got[SS]) == [[21, 25], [22, 23, 24], [26, 27, 28]], got)
    rows = [f10(n, 0, 1, 1, 1, 0, 0, 0) for n in (21, 22)]
    got, o = one(SN, rows, never)
    check("절점 줄의 구속은 끊어지지 않는 용접이면 글자 그대로다", o.of(SN) == [rows] and not got[SS] and run.cls(SN) == "exact", (got, say(SN)))
    got, o = one(SN, rows, pull)
    check("★… 당김으로 끊어지는 용접이면 그대로 두고 끊어지면 풀린다고 말한다", o.of(SN) == [rows] and run.cls(SN) == "approx" and "끊어지면" in run.why(SN), (got, say(SN)))
    got, o = one(SN, rows, shear)
    check("★… 전단으로도 끊어지는 용접이면 두 절점의 세트로 옮긴다", [r[0] for r in got[SN]] == [{22}] and [r[0] for r in got[SS]] == [{21, 25}] and run.cls(SN) == "approx", (got, say(SN)))
    # 절점 카드의 TC · RC
    fixed = [l for l in plate]
    fixed[1:5] = [node(21 + i, x + 3, y, z, 7, 7) for i, (x, y, z) in enumerate(CUBE[:4])]
    for name, weld, want in (("끊어지지 않는", never, ([{22, 23, 24}], [{21}])), ("전단으로 끊어지는", shear, ([{22, 23, 24}, {21, 25}], []))):
        rc, o, _ = run(BASE + fixed + [W, weld])
        ns = sets(o, "*SET_NODE_LIST")
        got = ([ns[int(cells(l)[0])] for b in o.of(SS) for l in b], [{int(cells(l)[0])} for b in o.of(SN) for l in b])
        check("★*NODE 의 TC · RC 도 %s 용접에서 살아남는다" % name, got == want and all(cells(l)[1:8] == ["0"] + ["1"] * 6 for k in (SS, SN) for b in o.of(k) for l in b), got)
    # 강제 운동
    move = [3, 2, 3, 1.0, 0, 0.0, 0.0]
    got, o = one(MS, [f10(32, *move)], never)
    check("★세트의 강제 운동 — 용접 절점은 _NODE 줄로 가른다(그대로면 세트의 나머지가 움직이지 않는다)", [r[0] for r in got[MS]] == [{26, 27, 28}] and [r[0] for r in got[MN]] == [{25}] and got[MN][0][1] == got[MS][0][1] == cells(f10(32, *move))[1:], got)
    check("… 근사로 말한다", run.cls(MS) == "approx" and "점용접" in run.why(MS) and "PRESCRIBED_MOTION_RIGID" not in o.keys(), say(MS))
    got, o = one(MS, [f10(34, *move), "*SET_NODE_LIST", f10(34), f10(21, 25, 26)], never)
    check("★두 절점이 모두 세트에 있으면 용접에는 한 줄이다(둘이면 starter 경고 312)", [r[0] for r in got[MS]] == [{26}] and len(got[MN]) == 1, got)
    got, o = one(MN, [f10(25, *move)], never)
    check("절점 하나의 강제 운동은 그대로다", o.of(MN) == [[f10(25, *move)]] and "점용접" in run.why(MN), (got, say(MN)))
    got, o = one(MS, [f10(32, 5, 2, 3, 1.0)], never)
    check("★회전 강제 운동도 용접 절점에 남는다", [r[0] for r in got[MN]] == [{25}] and got[MN][0][1][0] == "5" and run.cls(MS) == "approx", (got, say(MS)))
    # 초기 속도 — 강체는 마지막에 준 속도 하나를 통째로 받는다. 한쪽 절점만 1000 mm/s 이면 두 판의 평균이 500 이 아니라 625 다
    vel = lambda sid, v: [f10(sid), f10(v, 0.0, 0.0)]
    gen = lambda pid, v, styp=2: [f10(pid, styp, 0.0, v, 0.0, 0.0), f10(0.0)]
    cn = ["*SET_NODE_LIST", f10(33), f10(21, 25), "*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, 33)]
    for name, kw, card, weld, cls in (("위 판의 세트에만", IV, vel(32, 1000.0), never, "approx"), ("모든 절점에", IV, vel(0, 1000.0), never, "exact"), ("위 판(파트)에만", IG, gen(6, 1000.0), never, "approx"),
                                      ("두 판에 같은 값을 따로", IG, gen(5, 1000.0) + gen(6, 1000.0), never, "exact"), ("두 판에 다른 값을 따로", IG, gen(5, 500.0) + gen(6, 1000.0), never, "approx"),
                                      ("파트 세트로 두 판에", IG, gen(35, 1000.0, 1) + ["*SET_PART_LIST", f10(35), f10(5, 6)], never, "exact"), ("세트로 위 판에", IG, gen(32, 1000.0, 3), never, "approx"),
                                      ("절점 줄로 한쪽만", IV + "_NODE", [f10(25, 1000.0)], never, "approx"), ("절점 줄로 두 절점에 같은 값", IV + "_NODE", [f10(25, 1000.0), f10(21, 1000.0)], never, "exact"),
                                      ("용접 밖의 절점에", IV + "_NODE", [f10(26, 1000.0)], never, "exact"), ("절점 강체의 한쪽 파트에만", IG, gen(6, 1000.0), cn, "approx")):
        got, o = one(kw, card, weld)
        check("%s초기 속도 · %s — %s" % ("★" if cls == "approx" else "", name, "용접(강체) 전체가 그 속도를 받는다고 말한다" if cls == "approx" else "말할 것이 없다"),
              run.cls(kw) == cls and (cls == "exact" or ("절점 21 · 25" in run.why(kw) if weld is never else "강체 90" in run.why(kw))), say(kw))
    # 파트를 고른 중력
    grav = ["*LOAD_BODY_Z", f10(3, 9810.0), "*LOAD_BODY_PARTS", f10(35), "*SET_PART_LIST", f10(35)]
    got, o = one("", grav + [f10(1, 5, 6)], never)
    check("★모든 파트를 고른 *LOAD_BODY_PARTS 는 적지 않는다 — 적으면 용접 절점에 중력이 걸리지 않는다(처짐 0.01962 → 0.01472)", "*LOAD_BODY_PARTS" not in o.keys() and run.cls("*LOAD_BODY_PARTS") == "exact", say("*LOAD_BODY_PARTS"))
    got, o = one("", grav + [f10(5)], never)
    check("★일부 파트만 고르면 그 안의 점용접 절점에 중력이 빠진다고 말한다", "*LOAD_BODY_PARTS" in o.keys() and run.cls("*LOAD_BODY_PARTS") == "dropped" and "점용접 1 개" in run.why("*LOAD_BODY_PARTS"), say("*LOAD_BODY_PARTS"))
    got, o = one("", grav + [f10(1)], never)
    check("용접이 없는 파트만 고르면 그대로다", "*LOAD_BODY_PARTS" in o.keys() and run.cls("*LOAD_BODY_PARTS") == "exact", say("*LOAD_BODY_PARTS"))
    # LONG
    got, o = one(SS, [pinned], never, head="*KEYWORD LONG=Y", w=20, wide=longer)
    check("★LONG 덱에서도 절점 줄의 칸이 산다", got[SN] == [[{21}, ["0", "1", "1", "1", "0", "0", "0"]]] and got[SS] == [[{22, 23, 24}, ["0", "1", "1", "1", "0", "0", "0"]]], got)


def wall_nodes(run):
    """벽이 고르는 절점에 강체나 점용접의 절점이 든 덱 — starter 는 그 절점을 벽에서 뺀다. 강체 정육면체가 벽을 반쯤(절점 모두에 거는 벽) 또는 다(세트에 거는 벽) 지나가는 것을 엔진으로 쟀다(2026-12-26)"""
    print("Z6 강체 벽과 강체 · 점용접의 절점")
    P, G = "*RIGIDWALL_PLANAR", "*RIGIDWALL_GEOMETRIC_FLAT"
    face = lambda z: f10(0.0, 0.0, z, 0.0, 0.0, 1.0, 0.0)
    plane = lambda nsid=0, ex=0, box=0: [P, f10(nsid, ex, box), face(-0.5)]
    moving = lambda nsid=0: [P + "_MOVING", f10(nsid), face(-0.5), f10(0.005, 1000.0)]
    flat = lambda nsid=0: [G, f10(nsid), f10(-20.0, -20.0, -0.5, -20.0, -20.0, 1.0), f10(20.0, -20.0, -0.5, 40.0, 40.0)]
    pen = lambda v: ["*CONTROL_CONTACT", f10(0.1, v)]
    st = lambda sid, *ids: ["*SET_NODE_LIST", f10(sid), f10(*ids)]
    weld = ["*CONSTRAINED_SPOTWELD", f10(5, 101)]
    cn = ["*CONSTRAINED_NODAL_RIGID_BODY", f10(90, 0, 40)] + st(40, 5, 101)
    R, S9, S8 = TWO + RIGID3, st(9, 1, 2, 3, 301), st(8, *range(1, 9))
    # 묶는 접촉 — starter 는 묶인 종속(SURFA) 절점을 벽에서 뺀다(메시지 446). 두께 2 의 판을 종속 쪽으로 묶어 -0.5 의 벽에 1 m/s 로 떨어뜨리면 -2.0 까지 지나가고, 주 쪽으로 묶으면 -0.5 에서 선다(엔진, 2026-12-26)
    tie = lambda a, b, ta=3, kw="*CONTACT_TIED_SURFACE_TO_SURFACE": [kw, f10(a, b, ta, 3), f10(0.0), f10(1.0, 1.0)]
    for name, deck, says in (
            ("종속 파트 · 절점 모두", TWO + tie(1, 2) + plane(), True), ("종속 파트 · _OFFSET", TWO + tie(1, 2, kw="*CONTACT_TIED_SURFACE_TO_SURFACE_OFFSET") + plane(), True),
            ("종속 절점 세트", TWO + st(6, 101, 102) + tie(6, 1, 4, "*CONTACT_TIED_NODES_TO_SURFACE") + plane(), True), ("종속 세그먼트 세트", TWO + ["*SET_SEGMENT", f10(6), f10(5, 6, 7, 8)] + tie(6, 2, 0) + plane(), True),
            ("종속 파트 세트", TWO + ["*SET_PART_LIST", f10(6), f10(1)] + tie(6, 2, 2) + plane(), True), ("종속 절점이 든 세트의 벽", TWO + S8 + tie(1, 2) + plane(8), True), ("네모 판", TWO + tie(1, 2) + flat(), True),
            ("벽의 세트에 주 쪽만 들었다", TWO + S8 + tie(2, 1) + plane(8), False), ("종속 쪽을 NSIDEX 로 뺀 벽", TWO + S8 + tie(1, 2) + plane(0, 8), False),
            ("묶지 않는 접촉", TWO + tie(1, 2, kw="*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE") + plane(), False)):
        rc, o, _ = run(deck)
        kw = next(l for l in deck if l.startswith("*RIGIDWALL"))
        say = run.why(kw)
        check("%s묶음 · %s — %s" % ("★" if says else "", name, "묶인 절점은 벽에 걸리지 않는다고 말한다" if says else "말할 것이 없다"),
              kw in o.keys() and run.cls(kw) == ("approx" if says else "exact") and ("446" in say and "*CONTACT_TIED" in say) == says, (run.cls(kw), say))
    for name, deck, cls, words in (
            ("강체 · RWPNAL 없음 · 절점 모두", R + plane(), "approx", ("강체 3", "RWPNAL", "무게중심")),
            ("강체 · RWPNAL 1 · 절점 모두", R + pen(1.0) + plane(), "dropped", ("강체 3", "무게중심")),
            ("강체 · RWPNAL -1 · 절점 모두", R + pen(-1.0) + plane(), "dropped", ("강체 3", "무게중심")),
            ("강체 · RWPNAL 1 · 강체 절점이 든 세트", R + pen(1.0) + S9 + plane(9), "dropped", ("강체 3", "지나간다")),
            ("강체 · RWPNAL 0 · 강체 절점이 든 세트 — LS-DYNA 도 지나간다", R + pen(0.0) + S9 + plane(9), "exact", ()),
            ("강체 · RWPNAL 1 · 강체 절점이 없는 세트", R + pen(1.0) + S8 + plane(8), "exact", ()),
            ("강체 · RWPNAL 1 · NSIDEX 로 뺀 강체", R + pen(1.0) + st(7, *range(301, 309)) + plane(0, 7), "approx", ("강체 3", "NSIDEX", "무게중심")),
            ("강체 · RWPNAL 1 · 세트에서 NSIDEX 로 뺀 강체", R + pen(1.0) + S9 + st(7, 301) + plane(9, 7), "exact", ()),
            ("강체 · RWPNAL 1 · 상자", R + pen(1.0) + ["*DEFINE_BOX", f10(2, -1.0, 20.0, -1.0, 20.0, -1.0, 2.0)] + plane(0, 0, 2), "dropped", ("강체 3", "지나간다")),
            ("강체 · RWPNAL 1 · 강체가 없는 상자", R + pen(1.0) + ["*DEFINE_BOX", f10(2, -1.0, 20.0, -1.0, 2.0, -1.0, 2.0)] + plane(0, 0, 2), "exact", ()),
            ("강체 · RWPNAL 1 · 움직이는 벽 — LS-DYNA 는 강체를 보지 않는다", R + pen(1.0) + moving(), "approx", ("강체 3", "무게중심")),
            ("강체 · RWPNAL 1 · 움직이는 벽의 세트", R + pen(1.0) + S9 + moving(9), "exact", ()),
            ("강체 · RWPNAL 1 · 네모 판", R + pen(1.0) + flat(), "approx", ("강체 3", "무게중심")),
            ("절점 강체 · RWPNAL 1", TWO + cn + pen(1.0) + plane(), "dropped", ("강체 90",)),
            ("점용접 · 절점 모두", TWO + weld + plane(), "dropped", ("점용접(절점 5 · 101)", "가운데")),
            ("점용접 · 용접 절점이 든 세트", TWO + weld + st(9, 1, 2, 3, 101) + plane(9), "dropped", ("점용접(절점 5 · 101)", "지나간다")),
            ("점용접 · 용접 절점이 없는 세트", TWO + weld + st(9, 1, 2, 3) + plane(9), "exact", ()),
            ("점용접 · 네모 판", TWO + weld + flat(), "dropped", ("점용접(절점 5 · 101)",)),
            ("강체도 용접도 없는 덱", TWO + pen(1.0) + plane(), "exact", ())):
        rc, o, _ = run(deck)
        kw = next(l for l in deck if l.startswith("*RIGIDWALL"))
        say = run.why(kw)
        check("%s%s — %s" % ("★" if cls != "exact" else "", name, {"exact": "말할 것이 없다", "approx": "LS-DYNA 에서는 지나가는데 여기서는 선다고 말한다", "dropped": "벽이 붙들지 않는다고 말한다"}[cls]),
              run.cls(kw) == cls and all(w in say for w in words) and (cls != "exact" or "강체" not in say and "점용접" not in say) and kw in o.keys(), (run.cls(kw), say))
    rc, o, _ = run(TWO + RIGID3 + weld + pen(1.0) + S8 + [P, f10(8), face(-0.5), f10(0), face(-9.0)])
    check("★한 블록의 둘째 벽도 보고, 강체와 용접을 함께 말한다", run.cls(P) == "dropped" and "강체 3" in run.why(P) and "점용접" in run.why(P) and len(first(o, P)) == 4, (run.cls(P), run.why(P)))


def speeds(run):
    """초기 속도의 차례 — LS-DYNA 는 절점마다 적은 속도를 늘 쓰고(Vol_I 28-123 비고 2) 겹친 세트는 뒤엣것을 쓴다. starter 는 절점마다 적은 것을 세트의 것으로 덮고, 모두 0 인 카드를 읽지 않는다
    (엔진으로 쟀다 — 셸 두 장, 모두에 1000 mm/s · 1e-4 초. 아래 판에 준 500 이 없어져 0.0805 mm(제 속도면 0.0403), 0 을 준 판도 0.0805 mm)"""
    print("Z7 초기 속도 — 절점마다 적은 것 · 0 으로 되돌리는 것")
    V, N = "*INITIAL_VELOCITY", "*INITIAL_VELOCITY_NODE"
    st = lambda sid, *ids: ["*SET_NODE_LIST", f10(sid), f10(*ids)]
    every = lambda v=1000.0, nsid=0, ex=0: [V, f10(nsid, ex), f10(v, 0.0, 0.0)]
    own = lambda *ids: [N] + [f10(i, 500.0, 0.0, 0.0) for i in ids]
    S1, S2 = st(1, *range(1, 9)), st(2, *range(101, 109))
    ex = lambda o, i=0: sets(o, "*SET_NODE_LIST").get(whole(cells(o.of(V)[i][0])[1] or 0), set())
    for name, cards in (("모두에 준 속도 뒤", every() + own(1, 2)), ("모두에 준 속도 앞", own(1, 2) + every()), ("세트에 준 속도", S1 + every(1000.0, 1) + own(1, 2, 101))):
        rc, o, _ = run(TWO + cards)
        check("★절점마다 적은 속도 — %s: 그 절점을 NSIDEX 로 뺀다" % name, ex(o) == {1, 2} and len(o.of(N)[0]) == len([c for c in cards if c.endswith(f10(500.0, 0.0, 0.0))]) and run.cls(V) == run.cls(N) == "exact" and "INITIAL_VELOCITY_NODE" in run.why(V),
              (o.of(V), sets(o, "*SET_NODE_LIST"), run.why(V)))
    rc, o, _ = run(TWO + st(3, 3, 4) + every(1000.0, 0, 3) + own(1, 3))
    check("★이미 있는 NSIDEX — 뺀 절점에 더한다", ex(o) == {1, 3, 4}, (o.of(V), sets(o, "*SET_NODE_LIST")))
    rc, o, _ = run(TWO + S1 + every(1000.0, 1) + own(101, 102))
    check("겹치지 않는 절점 — 카드를 바꾸지 않는다", cells(o.of(V)[0][0])[:2] in (["1", "0"], ["1", ""], ["1"]) and "NSIDEX" not in run.why(V), (o.of(V), run.why(V)))
    rc, o, _ = run(TWO + S1 + S2 + every(1000.0, 1) + every(300.0) + own(5, 101))
    check("★속도 카드 둘 — 저마다 제 절점만 뺀다", [ex(o, 0), ex(o, 1)] == [{5}, {5, 101}], (o.of(V), sets(o, "*SET_NODE_LIST")))
    rc, o, _ = run(TWO + S1 + every() + every(0.0, 1))
    check("★뒤 세트에 준 0 — 아주 작은 수로 적는다", [float(cells(b[1])[0]) for b in o.of(V)] == [1000.0, 1e-20] and run.cls(V, 1) == "exact" and "1.0E-20" in run.why(V, 1), (o.of(V), run.why(V, 1)))
    rc, o, _ = run(TWO + S1 + every(0.0, 1) + every())
    check("앞에 적은 0 · 혼자 적은 0 — 그대로 둔다", [float(cells(b[1])[0]) for b in o.of(V)] == [0.0, 1000.0], o.of(V))
    rc, o, _ = run(TWO + S1 + every() + [V, f10(1), f10("&nope", 0.0, 0.0)])
    check("값을 모르는 변수 — 0 으로 보지 않는다", "1.0E-20" not in str(o.of(V)), o.of(V))
    rc, o, _ = run(TWO + every() + ["*DEFINE_BOX", f10(2, -1.0, 20.0, -1.0, 20.0, -1.0, 0.5), V, f10(0, 0, 2), f10(0.0, 0.0, -9.0)] + own(1))
    check("★상자로 고른 속도 — 상자를 푼 세트에서도 뺀다", [ex(o, 0), ex(o, 1)] == [{1}, {1}], (o.of(V), sets(o, "*SET_NODE_LIST")))


def ledger(run):
    print("H 대장 · 종료 코드")
    ctl = ["*CONTROL_CONTACT", f10(0.1), "*CONTROL_IMPLICIT_GENERAL", f10(1, 0.1), "*DATABASE_GLSTAT", f10(0.01), "*DATABASE_EXTENT_INTFOR", f10(1), "*INITIAL_STRAIN_SOLID", f10(1),
           "*INTERFACE_SPRINGBACK_LSDYNA", f10(0)]
    rc, o, rep = run(BASE + ctl)
    k = o.keys()
    check("말없이 버려지거나 거절당하는 카드는 파일에 없다", not {"*CONTROL_CONTACT", "*CONTROL_IMPLICIT_GENERAL", "*DATABASE_EXTENT_INTFOR", "*INITIAL_STRAIN_SOLID", "*INTERFACE_SPRINGBACK_LSDYNA"} & set(k), k)
    check("뺀 자리에 주석 한 줄이 남는다", "$ [export_solver] left out: *CONTROL_CONTACT" in o.raw and "$ [export_solver] left out: *INITIAL_STRAIN_SOLID" in o.raw)
    check("받는 출력 요청은 남긴다(뜻 없음으로 센다)", "*DATABASE_GLSTAT" in k and run.cls("*DATABASE_GLSTAT") == "ignored")
    check("못 옮긴 것이 있으면 rc 3", rc == 3 and rep["exit_code"] == 3)
    check("대장 블록 수 = 덱의 키워드 줄 수", len(rep["cards"]) == sum(l.startswith("*") for l in ["*KEYWORD"] + BASE + ctl + ["*END"]), len(rep["cards"]))
    bad = [c["keyword"] for c in rep["cards"] if c["class"] in ("exact", "approx") and c["keyword"] not in k]
    check("옮겼다고 적은 카드는 파일에 있다", not bad, bad)
    damp = ["*CONTROL_TIMESTEP", f10(0.0, 0.9, 0, 0.0, "-1.0E-07"), "*DAMPING_PART_STIFFNESS", f10(1, 0.1)]
    for name, more, want in (("명시", [], "approx"), ("암시", ["*CONTROL_IMPLICIT_GENERAL", f10(1, 0.1)], "dropped")):
        run(BASE + damp + more)
        check("%s 덱의 강성 비례 감쇠 — 모델만 옮기면 DT2MS 도 빠져 감쇠가 0 이 된다고 말한다" % name, run.cls("*DAMPING_PART_STIFFNESS") == want, run.why("*DAMPING_PART_STIFFNESS"))
    for name, first_, last_ in (("뒤가 짧다", 5.0, 1.0), ("뒤가 길다", 1.0, 5.0)):
        rc, o, rep = run(BASE + ["*CONTROL_TERMINATION", f10(first_), "*CONTROL_TERMINATION", f10(last_)])
        n = [c for c in rep["cards"] if c["keyword"] == "*CONTROL_TERMINATION"]
        check("★끝 시각이 여럿인 덱(%s) — 뒤의 것 하나만 남기고 말한다(starter 는 카드마다 /RUN 을 쓴다)" % name, [float(b[0]) for b in o.of("*CONTROL_TERMINATION")] == [last_] and [c["class"] for c in n] == ["approx"] * (len(n) - 1) + ["exact"], (o.of("*CONTROL_TERMINATION"), [c["class"] for c in n]))
    rc, o, rep = run(BASE, strict="true")
    check("strict — 근사가 있으면 rc 1 이고 파일이 없다", rc == 1 and o is None)
    for w, head in ((10, "*KEYWORD I10=Y"), (20, "*KEYWORD LONG=Y")):
        rw = 20 if w == 20 else 16
        n = ["*NODE"] + [("%%%dd" % w) % (i + 1) + "".join(("%%%d.7e" % rw) % x for x in c) for i, c in enumerate(CUBE)]
        wide = lambda l: "".join("%20s" % x for x in cells(l)) if w == 20 else l
        cards = n + ["*ELEMENT_SOLID", "".join(("%%%dd" % w) % x for x in (1, 1, 1, 2, 3, 4, 5, 6, 7, 8))] + ["*PART", "block", wide(f10(1, 1, 1)), "*SECTION_SOLID", wide(f10(1, 1)),
                 "*MAT_ELASTIC", wide(f10(1, "7.85E-09", "2.10E+05", 0.3))]
        rc, o, rep = run(cards, head=head)
        check("%s 덱 — 폭 머리와 줄이 그대로 나간다" % head, o is not None and o.raw.startswith(head + "\n") and o.of("*NODE")[0] == n[1:], o and o.raw[:200])


# starter 가 받는 재질 — 이름, 번호, 요소(S 솔리드 · s 셸 · c 적층 · b 보 · d 스프링 · t 안전띠), 법칙, 카드(재질 × 요소마다 작은 덱을 starter 에 넣어 정한 표 — 2026-12-23)
RO, YM = "7.85E-09", "2.10E+05"
BASIC = f10(1, RO, YM, 0.3, 300.0, 1000.0)
READ = [("SOIL_AND_FOAM", "005", "S", "LAW21", [f10(1, "1.0E-09", 10.0, 20.0, 1.0, 0.1, 0.01, -1.0), f10(0.0, 0, 6)]), ("BLATZ-KO_RUBBER", "007", "Ss", "LAW42", [f10(1, "1.0E-09", 1.0)]),
        ("ISOTROPIC_ELASTIC_PLASTIC", "012", "Ss", "LAW2", [f10(1, RO, "8.0E+04", 300.0, 1000.0, "1.7E+05")]), ("POWER_LAW_PLASTICITY", "018", "Ssb", "LAW44", [f10(1, RO, YM, 0.3, 500.0, 0.2), f10(0.0)]),
        ("STRAIN_RATE_DEPENDENT_PLASTICITY", "019", "Ss", "LAW121", [f10(1, RO, YM, 0.3), f10(5, 1000.0, 0, 0, 0)]), ("HONEYCOMB", "026", "S", "LAW50", [f10(1, "1.0E-10", 1000.0, 0.3, 50.0, 0.2), f10(5, 5, 5, 5), f10(100.0, 100.0, 100.0)]),
        ("SHAPE_MEMORY", "030", "Ss", "LAW71", [f10(1, RO, "6.0E+04", 0.3), f10(500.0, 600.0, 300.0, 200.0, 0.05)]), ("LAMINATED_GLASS", "032", "s", "LAW27", [f10(1, RO, "7.0E+04", 0.22, 60.0, 0.0, 0.001), f10(0.4, 10.0, 10.0), f10(0.0, 1.0)]),
        ("FABRIC", "034", "s", "LAW19", [f10(1, "8.0E-10", 300.0, 300.0, "", 0.3, 0.3), f10(50.0), f10(0.0), f10(0.0), f10(0.0)]), ("ENHANCED_COMPOSITE_DAMAGE", "054", "Sc", "LAW127", [f10(1, "1.6E-09", "1.3E+05", 9000.0)]),
        ("ENHANCED_COMPOSITE_DAMAGE", "055", "c", "LAW127", [f10(1, "1.6E-09", "1.3E+05", 9000.0)]), ("LAMINATED_COMPOSITE_FABRIC", "058", "Ssc", "LAW125", [f10(1, "1.6E-09", "6.0E+04", "6.0E+04")]),
        ("KELVIN-MAXWELL_VISCOELASTIC", "061", "S", "LAW40", [f10(1, "1.0E-09", 2000.0, 10.0, 5.0, 0.1)]), ("LOW_DENSITY_VISCOUS_FOAM", "073", "S", "LAW90", [f10(1, "5.0E-11", 30.0, 5), f10(1.0, 0.0, 0, 0, 0, 0, 0, 1), f10(1.0, 10.0)]),
        ("PLASTICITY_WITH_DAMAGE", "081", "Ssb", "LAW44", [BASIC, f10(0.0), f10(0.0), f10(0.0)]), ("FU_CHANG_FOAM", "083", "S", "LAW90", [f10(1, "5.0E-11", 30.0, 0.0, 1.0, 0.0, 0.1, 5), f10(0.0)]),
        ("SOFT_TISSUE", "091", "Ss", "LAW42", [f10(1, "1.0E-09", 1.0, 0.1)]), ("SIMPLIFIED_JOHNSON_COOK", "098", "Ssb", "LAW2", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3)]),
        ("SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", "099", "Ss", "LAW2", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3)]), ("SPOTWELD", "100", "S", "LAW59", [BASIC, f10(0.0)]),
        ("SPOTWELD_DAMAGE-FAILURE", "100_DAMAGE-FAILURE", "S", "LAW59", [BASIC, f10(0.0)]), ("DAMAGE_2", "105", "Ss", "LAW44", [BASIC, f10(0.0), f10(0.0), f10(0.0), f10(0.0)]),
        ("JOHNSON_HOLMQUIST_CONCRETE", "111", "S", "LAW126", [f10(1, RO, "1.5E+04", 0.79)]), ("MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "123", "s", "LAW44", [BASIC, f10(0.0), f10(0.0), f10(0.0)]),
        ("PLASTICITY_COMPRESSION_TENSION", "124", "Ss", "LAW66", [f10(1, RO, YM, 0.3), f10(5, 5)]), ("MODIFIED_HONEYCOMB", "126", "S", "LAW50", [f10(1, "1.0E-10", 1000.0, 0.3), f10(5, 5, 5, 5)]),
        ("DESHPANDE_FLECK_FOAM", "154", "S", "LAW115", [f10(1, "5.0E-10", 500.0, 0.0, 2.0, 5.0), f10(2.0)]), ("MUSCLE", "156", "b", "TYPE46", [f10(1, "1.0E-09", 1.0)]), ("ARUP_ADHESIVE", "169", "S", "LAW169", [f10(1, "1.0E-09", 2000.0, 0.3)]),
        ("HILL_FOAM", "177", "S", "LAW62", [f10(1, "1.0E-10", 10.0, 0.3), f10(1.0), f10(2.0)]), ("SIMPLIFIED_RUBBER_WITH_DAMAGE", "183", "S", "LAW88", [f10(1, "1.0E-09", 2000.0), f10(1.0, 1.0, 1.0, 5)]),
        ("SAMP-1", "187", "Ss", "LAW76", [f10(1, "1.0E-09", 2000.0, 800.0, 2000.0, 0.35), f10(5)]), ("TABULATED_JOHNSON_COOK", "224", "Ss", "LAW109", [f10(1, RO, YM, 0.3), f10(5, 0, 5)]),
        ("COHESIVE_MIXED_MODE_ELASTOPLASTIC_RATE", "240", "S", "LAW116", [f10(1, "1.0E-09", 0, 1.0, 2000.0, 800.0)]), ("TOUGHENED_ADHESIVE_POLYMER", "252", "S", "LAW120", [f10(1, "1.0E-09", 2000.0, 0.35), f10(0)]),
        ("TRANSVERSELY_ANISOTROPIC_ELASTIC_PLASTIC", "037", "s", "LAW43", [f10(1, RO, YM, 0.3, 300.0, 1000.0, 1.5, 5)]),
        ("ELASTIC_FLUID", "001_FLUID", "S", "LAW6", [f10(1, "1.0E-09", 0.0, 0.0, 0.0, 0.0, 2000.0)]), ("PIECEWISE_LINEAR_PLASTICITY_LOG_INTERPOLATION", "024_LOG_INTERPOLATION", "Ss", "LAW44", [BASIC, f10(0.0), f10(0.0), f10(0.0)]),
        ("LINEAR_ELASTIC_DISCRETE_BEAM", "066", "b", "LAW108", [f10(1, "1.0E-09", 100.0)]), ("NONLINEAR_ELASTIC_DISCRETE_BEAM", "067", "b", "LAW108", [f10(1, "1.0E-09", 5)]), ("NONLINEAR_PLASTIC_DISCRETE_BEAM", "068", "b", "LAW108", [f10(1, "1.0E-09", 100.0), f10(0.0), f10(5)]),
        ("CABLE_DISCRETE_BEAM", "071", "b", "LAW113", [f10(1, "1.0E-09", 1000.0)]), ("ELASTIC_SPRING_DISCRETE_BEAM", "074", "b", "LAW113", [f10(1, "1.0E-09", 100.0)]), ("GENERAL_NONLINEAR_6DOF_DISCRETE_BEAM", "119", "b", "LAW108", [f10(1, "1.0E-09", 100.0), f10(5)]),
        ("GENERAL_NONLINEAR_1DOF_DISCRETE_BEAM", "121", "b", "LAW108", [f10(1, "1.0E-09", 100.0), f10(5)]), ("GENERAL_SPRING_DISCRETE_BEAM", "196", "b", "LAW108", [f10(1, "1.0E-09", 0), f10(1, 0, 100.0), f10(0, 0)]),
        ("SPRING_ELASTIC", "S01", "d", "LAW108", [f10(1, 100.0)]), ("DAMPER_VISCOUS", "S02", "d", "LAW108", [f10(1, 100.0)]), ("SPRING_ELASTOPLASTIC", "S03", "d", "LAW108", [f10(1, 100.0, 1.0, 5.0)]),
        ("SPRING_NONLINEAR_ELASTIC", "S04", "d", "LAW108", [f10(1, 5)]), ("DAMPER_NONLINEAR_VISCOUS", "S05", "d", "LAW108", [f10(1, 5)]), ("SPRING_GENERAL_NONLINEAR", "S06", "d", "LAW108", [f10(1, 5, 5)]),
        ("SPRING_INELASTIC", "S08", "d", "LAW108", [f10(1, 5, 100.0)]), ("SPRING_MUSCLE", "S15", "d", "TYPE46", [f10(1, 10.0)]), ("SEATBELT", "B01", "t", "LAW114", [f10(1, "1.0E-06", 5, 5, 0.1)])]
# 0 도 LS-DYNA 의 기본값으로 읽지 않는 칸 — 비면 매뉴얼의 기본값을 적는다
GIVE = {"SIMPLIFIED_JOHNSON_COOK": {"r2c8": "1.0"}, "SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE": {"r2c8": "1.0"}, "DAMAGE_2": {"r3c1": "1.0e-10", "r3c2": "1.5", "r3c3": "0.5"}, "SPRING_MUSCLE": {"r1c2": "1.0"}, "TABULATED_JOHNSON_COOK": {"r1c7": "1.0"}}
# 받지 않는 재질 · 멈추는 쓰임 — 이름, 요소(4 사면체 · T 두꺼운 셸까지), 까닭의 낱말, 탄성으로 대신하나, 카드
STOP = [("PLASTICITY_WITH_DAMAGE_ORTHO", "S", "옮기지 못한다", True, [BASIC]), ("082", "S", "옮기지 못한다", True, [BASIC]), ("PLASTICITY_WITH_DAMAGE_STOCHASTIC", "S", "옮기지 못한다", True, [BASIC]), ("GURSON", "S", "옮기지 못한다", True, [BASIC]),
        ("TABULATED_JOHNSON_COOK_GYS", "S", "옮기지 못한다", True, [f10(1, RO, YM, 0.3), f10(5, 0, 5)]), ("TABULATED_JOHNSON_COOK", "S", "LCF", True, [f10(1, RO, YM, 0.3), f10(5, 0, 0)]), ("HILL_3R", "s", "LCID", True, [f10(1, RO, YM, 0.3, 2), f10(1.5)]),
        ("TRANSVERSELY_ANISOTROPIC_ELASTIC_PLASTIC", "s", "HLCID", True, [f10(1, RO, YM, 0.3, 300.0, 1000.0, 1.5)]), ("HILL_3R", "T", "3046", True, [f10(1, RO, YM, 0.3, 3), f10(1.5, 1.5, 1.5, 5)]),
        ("TRANSVERSELY_ANISOTROPIC_ELASTIC_PLASTIC", "T", "3046", True, [f10(1, RO, YM, 0.3, 300.0, 1000.0, 1.5, 5)]), ("PLASTICITY_COMPRESSION_TENSION", "b", "3046", True, [f10(1, RO, YM, 0.3), f10(5, 5)]), ("SPOTWELD", "4", "226", True, [BASIC]),
        ("SPOTWELD_DAMAGE-FAILURE", "4", "226", True, [BASIC]), ("ARUP_ADHESIVE", "4", "226", True, [f10(1, "1.0E-09", 2000.0, 0.3)]), ("SPOTWELD", "b", "ELFORM 9", True, [BASIC]), ("SPOTWELD_DAMAGE-FAILURE", "b", "ELFORM 9", True, [BASIC]),
        ("ENHANCED_COMPOSITE_DAMAGE", "s", "3047", False, [f10(1, RO, YM, 9000.0)]), ("ENHANCED_COMPOSITE_DAMAGE", "T", "526", False, [f10(1, RO, YM, 9000.0)]), ("LAMINATED_COMPOSITE_FABRIC", "T", "526", False, [f10(1, RO, YM, 9000.0)]),
        ("LAMINATED_GLASS", "T", "3046", False, [f10(1, RO, YM, 0.22)]), ("HYPERELASTIC_RUBBER", "s", "3046", False, [f10(1, "1.0E-09", 0.495, 0), f10(0.5, 0.1)]), ("HYPERELASTIC_RUBBER", "c", "3046", False, [f10(1, "1.0E-09", 0.495, 0), f10(0.5, 0.1)]),
        ("MOONEY-RIVLIN_RUBBER", "b", "3046", False, [f10(1, "1.0E-09", 0.495, 0.5, 0.1), f10(0.0)]), ("LOW_DENSITY_VISCOUS_FOAM", "S", "LCID2", False, [f10(1, "5.0E-11", 30.0, 5), f10(1.0, 0.0, 0, 0, 5)]),
        ("LOW_DENSITY_VISCOUS_FOAM", "S", "Gi", False, [f10(1, "5.0E-11", 30.0, 5), f10(1.0)]), ("SOIL_AND_FOAM", "S", "부피 변형률", False, [f10(1, "1.0E-09", 10.0, 20.0), f10(0.0, 0, 5)]),
        ("SOIL_AND_FOAM", "S", "부피 변형률", False, [f10(1, "1.0E-09", 10.0, 20.0), f10(0.0, 0, 0), f10(0.0, -0.1), f10(0.0), f10(0.0, 1.0), f10(0.0)]), ("SPRING_MAXWELL", "d", "나란히 있는 재질이 아니다", False, [f10(1, 100.0, 50.0, 1.0)]),
        ("S13", "d", "나란히 있는 재질이 아니다", False, [f10(1, 0.1, 10.0)]), ("MADE_UP_NAME", "S", "자리를 모르는 재질", False, [BASIC]), ("SEATBELT", "B", "네 절점", False, [f10(1, "1.0E-06", 5, 5, 0.1)]), ("SEATBELT_2D", "B", "네 절점", False, [f10(1, "1.0E-06", 5, 5, 0.1)])]
USES = {"S": SOLID + PART + SEC, "4": ["*ELEMENT_SOLID", el(1, 1, 1, 2, 3, 5, 5, 5, 5, 5)] + PART + ["*SECTION_SOLID", f10(1, 10)], "T": ["*ELEMENT_TSHELL", el(1, 1, *range(1, 9))] + PART + ["*SECTION_TSHELL", f10(1, 1, 1.0, 3)],
        "s": ["*ELEMENT_SHELL", el(1, 1, 1, 2, 3, 4)] + PART + ["*SECTION_SHELL", f10(1, 2, 0.8333333, 3), f10(0.5)], "c": ["*ELEMENT_SHELL", el(1, 1, 1, 2, 3, 4), "*PART_COMPOSITE", "lam", f10(1, 2), f10(1, 0.5, 0.0, 0, 1, 0.5, 90.0, 0)],
        "b": ["*ELEMENT_BEAM", el(1, 1, 1, 2, 3)] + PART + ["*SECTION_BEAM", f10(1, 1, 1.0, 2, 1), f10(0.2, 0.2)], "d": ["*ELEMENT_DISCRETE", el(1, 1, 1, 2)] + PART + ["*SECTION_DISCRETE", f10(1, 0), f10(0.0)],
        "w": ["*ELEMENT_BEAM", el(1, 1, 1, 2, 3)] + PART + ["*SECTION_BEAM", f10(1, 9, 1.0, 2, 1), f10(0.2, 0.2)], "e": SOLID + ["*PART", "block", f10(1, 1, 1, 6)] + SEC + ["*EOS_GRUNEISEN", f10(6, 3900.0, 1.49), f10(0.0)],
        "t": ["*ELEMENT_SEATBELT", el(1, 1, 1, 2)] + PART + ["*SECTION_SEATBELT", f10(1)], "B": ["*ELEMENT_SEATBELT", el(1, 1, 1, 2, 0) + "%16s%8d%8d" % ("0.0", 4, 3)] + PART + ["*SECTION_SHELL", f10(1, 9), f10(0.5)]}
CURVES = ["*DEFINE_CURVE", f10(5), "%20g%20g" % (0, 1), "%20g%20g" % (1, 2), "*DEFINE_CURVE", f10(6), "%20g%20g" % (-1, 9), "%20g%20g" % (0, 0)]


def received(run):
    print("S 재질 — starter 가 받는 것은 카드를 그대로 두고, 멈추는 쓰임만 받지 않는 재질로")
    base = lambda use: ["*NODE"] + NODES + USES[use] + END
    for name, num, uses, law, rows in READ:
        bad = []
        want = zeros(rows, **GIVE.get(name, {}))
        for use in uses:
            for kw in ("*MAT_" + name, "*MAT_" + num):
                rc, o, rep = run(base(use) + [kw] + rows + CURVES)
                got = o.of("*MAT_" + name) if o else None
                if rc != 3 or got != [want] or run.cls(kw) != "approx" or law not in run.why(kw) or o.of("*MAT_ELASTIC"):
                    bad.append((kw, use, rc, got, run.cls(kw), run.why(kw), rep.get("error")))
        check("★%s — 이름으로도 번호로도 카드의 값이 그대로 남고 %s 로 읽힌다고 말한다" % (name, law), not bad, (want, bad[:1]))
    for name, use, word, swapped, rows in STOP:
        kw = "*MAT_" + name
        rc, o, rep = run(base(use) + [kw] + rows + CURVES)
        if swapped:
            c = cells((o.of("*MAT_ELASTIC") or o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY"))[0][0]) if o and (o.of("*MAT_ELASTIC") or o.of("*MAT_PIECEWISE_LINEAR_PLASTICITY")) else []
            check("★%s · %s — 까닭을 말하고 그 값의 탄성으로 대신한다" % (name, use), rc == 3 and run.cls(kw) == "dropped" and word in run.why(kw) and "읽힌다" not in run.why(kw) and "대신 탄성 재질" in run.why(kw) and
                  [float(x) for x in c[1:4]] == [float(x) for x in cells(rows[0])[1:4]], (rc, run.why(kw), c, rep.get("error")))
        else:
            check("★%s · %s — 탄성으로 바꿀 값도 없으면 쓰지 않고 까닭을 말한다" % (name, use), rc == 1 and o is None and word in rep["error"], (rc, rep.get("error")))
    rc, o, rep = run(base("c") + ["*MAT_GENERAL_VISCOELASTIC", f10(1, "1.0E-09", 2000.0), f10(0), f10(10.0, 100.0), f10(1.0, 0.0)])
    check("★적층의 층이 쓰는 일반 점탄성 재질은 초탄성 식으로 바꾸지 않는다(셸에 쓰면 오류 3046)", o is not None and o.of("*MAT_GENERAL_VISCOELASTIC") and not o.of("*MAT_HYPERELASTIC_RUBBER") and "셸 파트" in run.why("*MAT_GENERAL_VISCOELASTIC"), o and o.keys())

    # 덱에 없는 곡선을 가리키는 받는 재질 — 받지 못하는 재질처럼
    for name, use, rows, swapped in (("PLASTICITY_WITH_DAMAGE", "S", [BASIC, f10(0.0, 0.0, 77)], True), ("PLASTICITY_WITH_DAMAGE", "S", [BASIC, f10(0.0, 0.0, 0, 0, 0.0, 0, 77)], True), ("SAMP-1", "S", [f10(1, "1.0E-09", 2000.0, 800.0), f10(77)], False),
                                     ("GENERAL_NONLINEAR_6DOF_DISCRETE_BEAM", "b", [f10(1, "1.0E-09", 100.0), f10(5), f10(0), f10(0), f10(0, 0, 77)], False), ("SPRING_NONLINEAR_ELASTIC", "d", [f10(1, 77)], False), ("SEATBELT", "t", [f10(1, "1.0E-06", 5, 77)], False)):
        rc, o, rep = run(base(use) + ["*MAT_" + name] + rows + CURVES)
        check("★%s 가 덱에 없는 곡선 77 을 쓰면 그대로 두지 않는다(starter 오류 2000)" % name, (rc == 3 and "곡선 77" in run.why("*MAT_" + name) and len(o.of("*MAT_ELASTIC")) == 1) if swapped else (rc == 1 and "곡선 77" in rep["error"]),
              (rc, run.why("*MAT_" + name), rep.get("error")))

    table = ["*DEFINE_TABLE_2D", f10(8), "%20g%20d" % (0, 5), "%20g%20d" % (1, 5)]
    for name, row, cell in (("SPRING_NONLINEAR_ELASTIC", f10(1, 8), "LCD"), ("SPRING_GENERAL_NONLINEAR", f10(1, 8, 5), "LCDL"), ("SPRING_GENERAL_NONLINEAR", f10(1, 5, 8), "LCDU")):
        rc, o, rep = run(base("d") + ["*MAT_" + name, row] + CURVES + table)
        check("★%s 의 %s 를 표로 주면 쓰지 않고 까닭을 말한다(starter 오류 126)" % (name, cell), rc == 1 and o is None and "(%s)" % cell in rep["error"] and "표" in rep["error"], (rc, rep.get("error")))
        rc, o, rep = run(base("d") + ["*MAT_" + name, row.replace("8", "5")] + CURVES + table)
        check("%s 의 %s 가 곡선이면 그대로" % (name, cell), rc == 3 and run.cls("*MAT_" + name) == "approx", (rc, run.why("*MAT_" + name)))

    # 점용접 보 — starter 는 원 단면과 *CONTROL_UNITS 를 요구한다(오류 178 · 60 · 200040)
    weld = lambda cst, *t: ["*NODE"] + NODES + ["*ELEMENT_BEAM", el(1, 1, 1, 2, 3)] + PART + ["*SECTION_BEAM", f10(1, 9, 1.0, 2, cst), f10(*t)] + END
    mat = ["*MAT_SPOTWELD", BASIC, f10(0.0)]
    rc, o, _ = run(weld(1, 0.5) + mat)
    s = o.of("*SECTION_BEAM")[0]
    check("★점용접 보 — 빈 TS2 를 TS1 로 채운다(빈 채면 starter 가 지름을 반으로 읽는다)", [float(x or 0) for x in cells(s[1].ljust(40))] == [0.5, 0.5, 0, 0] and cells(s[0])[1] == "9", s)
    check("★점용접 보 — starter 가 찾는 *CONTROL_UNITS 를 적고 말한다", [cells(b[0]) for b in o.of("*CONTROL_UNITS")] == [["m", "sec", "kg", "k"]] and "CONTROL_UNITS" in run.why("*MAT_SPOTWELD") and "*CONTROL_UNITS 를 더함" in _["target_detail"]["rewrites"], _["target_detail"])
    rc, o, _ = run(weld(1, 0.5, 0.5, 0.2, 0.2) + mat + ["*CONTROL_UNITS", f10("mm", "s", "ton", "k")])
    check("덱에 *CONTROL_UNITS 가 있으면 그것을 쓴다 · 관의 안지름은 그대로", o.of("*CONTROL_UNITS") == [[f10("mm", "s", "ton", "k")]] and o.of("*SECTION_BEAM")[0][1] == f10(0.5, 0.5, 0.2, 0.2), o.of("*SECTION_BEAM"))
    rc, o, _ = run(weld(0, 0.5, 0.5, 0.2, 0.2) + mat)
    s = o.of("*SECTION_BEAM")[0]
    check("★네모 점용접 보 — 넓이가 같은 원(지름 √(4 · 0.5 · 0.2 / π))으로 적고 말한다", float(cells(s[0])[4]) == 1 and [abs(float(x) - y) < 1e-6 for x, y in zip(cells(s[1])[:4], (.3568248, .3568248, 0, 0))] == [True] * 4 and "넓이가 같은 원" in run.why("*SECTION_BEAM"), s)
    rc, o, _ = run(weld(1, 0.5, 0.5) + ["*MAT_SPOTWELD_DA", BASIC, f10(0.0)])
    check("★탄성으로 대신한 점용접 보는 ELFORM 1 로 — 그대로면 속성이 안 생겨 starter 가 멈춘다", cells(o.of("*SECTION_BEAM")[0][0])[1] == "1" and len(o.of("*MAT_ELASTIC")) == 1 and not o.of("*CONTROL_UNITS") and "ELFORM 1" in run.why("*SECTION_BEAM"), o.keys())
    rc, o, _ = run(base("S") + mat)
    check("점용접 솔리드에는 *CONTROL_UNITS 를 더하지 않는다", o is not None and not o.of("*CONTROL_UNITS"), o and o.keys())

    # 점용접 섹션을 다른 재질의 파트가 함께 쓴다 — starter 가 그 파트의 속성을 만들지 못한다(오류 178 · 60 · 225)
    def shared(cst, *t, more=(), wide=False):
        d = ["*NODE"] + NODES + ["*ELEMENT_BEAM", el(1, 1, 1, 2, 3), el(2, 2, 5, 6, 7), "*PART", "bar", f10(1, 1, 1), "*PART", "weld", f10(2, 1, 2), "*SECTION_BEAM", f10(1, 9, 1.0, 2, cst), f10(*t)] + END + MAT + ["*MAT_SPOTWELD", f10(2, RO, YM, 0.3, 300.0, 1000.0), f10(0.0)] + list(more)
        rc, o, _ = run(longer(d) if wide else d, **({"head": "*KEYWORD LONG=Y"} if wide else {}))
        val = lambda l: [float(x or 0) for x in (cells(l, 20 if wide else 10) + [""] * 8)[:8]]
        secs = {val(b[0])[0]: [val(l) for l in b] for b in o.of("*SECTION_BEAM")}
        return {val(b[1])[0]: secs.get(val(b[1])[1]) for b in o.of("*PART")}, o
    for name, t, cst, want, grade in (("속이 찬 봉", (0.5,), 1, [0.5, 0.5], "approx"), ("관 — 안지름은 옮기지 못한다", (0.5, 0.5, 0.2, 0.2), 1, [0.5, 0.5], "dropped"), ("네모", (0.5, 0.5, 0.2, 0.2), 0, [0.5, 0.2], "approx")):
        for wide in (False, True):
            by, o = shared(cst, *t, wide=wide)
            check("★점용접 섹션을 함께 쓰는 탄성 보(%s%s) — ELFORM 1 의 사본을 건다" % (name, " · LONG" if wide else ""), by[2] and by[2][0][1] == 9 and by[1] and by[1][0][1] == 1 and by[1][0][4] == cst and by[1][1][:2] == want and by[1][0][0] != by[2][0][0] and
                  run.cls("*SECTION_BEAM") == grade and "파트 1" in run.why("*SECTION_BEAM"), (by, run.why("*SECTION_BEAM")))
    rc, o, _ = run(["*NODE"] + NODES + ["*ELEMENT_BEAM", el(1, 1, 1, 2, 3), el(2, 2, 5, 6, 7), "*PART", "bar", f10(1, 1, 1), "weld", f10(2, 1, 2), "*SECTION_BEAM", f10(1, 9, 1.0, 2, 1), f10(0.5)] + END + MAT + ["*MAT_SPOTWELD", f10(2, RO, YM, 0.3, 300.0, 1000.0), f10(0.0)])
    parts = o.of("*PART")[0]
    check("★겹쳐 적은 *PART — 사본은 점용접 재질이 아닌 파트의 줄에만 건다", [cells(parts[i])[:2] for i in (1, 3)] == [["1", "2"], ["2", "1"]], parts)
    by, o = shared(1, 0.5, more=["*PART", "unused", f10(3, 1, 1)])
    check("★요소가 없는 파트에도 사본을 건다 — starter 는 그 파트의 속성도 찾다 멈춘다(오류 178)", len(o.of("*SECTION_BEAM")) == 2 and by[3] and by[3][0][1] == 1 and by[1] == by[3] and "파트 1 · 3 " in run.why("*SECTION_BEAM"), (by, run.why("*SECTION_BEAM")))

    # 안전띠 — 읽지 않는 칸
    belt = ["*NODE"] + NODES + ["*ELEMENT_SEATBELT", el(1, 1, 1, 2, 7) + "%16s" % "2.5"] + PART + ["*SECTION_SEATBELT", f10(1)] + END + CURVES + ["*MAT_SEATBELT", f10(1, "1.0E-06", 5, 5, 0.1)]
    rc, o, _ = run(belt)
    check("★안전띠 요소 — 읽히지 않는 처음 늘어짐(SLEN)과 감개(SBRID)를 말한다", rc == 3 and run.cls("*ELEMENT_SEATBELT") == "approx" and "SBRID 7" in run.why("*ELEMENT_SEATBELT") and "SLEN(처음 늘어짐) 2.5" in run.why("*ELEMENT_SEATBELT") and len(o.of("*ELEMENT_SEATBELT")) == 1,
          run.why("*ELEMENT_SEATBELT"))
    rc, o, _ = run(belt[:9] + ["*ELEMENT_SEATBELT", el(1, 1, 1, 2) + "%8s%16s" % ("&r", "&slack")] + belt[11:] + ["*PARAMETER", "R slack   2.1234567", "*PARAMETER", "I r       7"])
    check("안전띠 요소 — 8 · 16 자 칸의 변수를 제 칸에서 푼다", o is not None and [(l[32:40].strip(), float(l[40:56])) for l in o.of("*ELEMENT_SEATBELT")[0]] == [("7", 2.1234567)] and "SLEN(처음 늘어짐) 2.12" in run.why("*ELEMENT_SEATBELT"), o and o.of("*ELEMENT_SEATBELT"))
    rc, o, rep = run(base("S") + ["*MAT_SOIL_AND_FOAM", f10(1, "1.0E-09", 10.0, 20.0, 1.0, 0.1, 0.01, -1.0), f10(0.0, 0, 6), "*DEFINE_CURVE", f10(6), "%20g%20g" % (0, 0), "%20g%20g" % (-1, 9)])
    check("흙 재질 — 부피 변형률이 거꾸로 적힌 곡선은 받지 않는다", rc == 1 and "부피 변형률" in rep["error"], (rc, rep.get("error")))


# 매뉴얼에 기본값이 없어 비면 starter 가 멈추는 칸 — 이름, 요소, 카드, (줄, 칸, 오류 번호) …
_ALUM = f10(1, "2.7E-09", "7.0E+04", 0.33, 200.0, 500.0)
NEED = [("ELASTIC", "S", [f10(1, RO, YM, 0.3)], (1, 3, "683")), ("PIECEWISE_LINEAR_PLASTICITY", "S", [_ALUM], (1, 3, "276")), ("MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "s", [_ALUM], (1, 3, "276")),
        ("PLASTICITY_WITH_DAMAGE", "S", [_ALUM], (1, 3, "276")), ("DAMAGE_2", "S", [_ALUM, f10(0.0), f10(0.1, 2.0, 0.5)], (1, 3, "276")),
        ("SIMPLIFIED_JOHNSON_COOK", "S", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 0, 0, 0, 1.0)], (1, 3, "276"), (2, 1, "301")),
        ("SIMPLIFIED_JOHNSON_COOK_ORTHOTROPIC_DAMAGE", "S", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 0, 0, 0, 1.0)], (1, 3, "276"), (2, 1, "301")),
        ("ISOTROPIC_ELASTIC_PLASTIC", "S", [f10(1, RO, "8.0E+04", 300.0, 1000.0, "1.7E+05")], (1, 3, "276"), (1, 4, "301"), (1, 6, "300")), ("BLATZ-KO_RUBBER", "S", [f10(1, "1.0E-09", 1.0)], (1, 3, "828")),
        ("KELVIN-MAXWELL_VISCOELASTIC", "S", [f10(1, "1.0E-09", 2000.0, 10.0, 5.0, 0.1)], (1, 3, "49"), (1, 4, "49")), ("SPOTWELD", "w", [BASIC], (1, 3, "156")), ("FABRIC", "s", [f10(1, "8.0E-10", 300.0, 300.0, "", 0.3, 0.3), f10(50.0)], (1, 3, "306")),
        ("ENHANCED_COMPOSITE_DAMAGE", "S", [f10(1, "1.6E-09", "1.3E+05", 9000.0, "", 0.02)], (1, 4, "307")), ("LAMINATED_GLASS", "s", [f10(1, RO, "7.0E+04", 0.22, 60.0, 0, 0.001), f10(0.4, 10.0, 10.0), f10(0.0, 1.0)], (1, 7, "208")),
        ("LOW_DENSITY_FOAM", "S", [f10(1, "5.0E-11", 30.0, 5)], (1, 4, "866")), ("LOW_DENSITY_VISCOUS_FOAM", "S", [f10(1, "5.0E-11", 30.0, 5), f10(1.0, 0.0, 0, 0, 0, 0, 0, 1), f10(1.0, 10.0)], (1, 4, "126")),
        ("PLASTICITY_COMPRESSION_TENSION", "S", [f10(1, RO, YM, 0.3), f10(5, 5)], (2, 1, "126"), (2, 2, "126")), ("SAMP-1", "S", [f10(1, "1.0E-09", 2000.0, 800.0, 2000.0, 0.35), f10(5)], (2, 1, "126")),
        ("STRAIN_RATE_DEPENDENT_PLASTICITY", "S", [f10(1, RO, YM, 0.3), f10(5, 1000.0)], (2, 1, "2060")), ("SHAPE_MEMORY", "S", [f10(1, RO, "6.0E+04", 0.3), f10(500.0, 600.0, 300.0, 200.0, 0.05)], (2, 2, "1122"), (2, 3, "1123")),
        ("SOIL_AND_FOAM", "S", [f10(1, "1.0E-09", 10.0, 20.0, 1.0, 0.1, 0.01, -1.0), f10(0.0, 0, 6)], (1, 4, "829")), ("SPRING_ELASTOPLASTIC", "d", [f10(1, 100.0, 1.0, 5.0)], (1, 2, "156"), (1, 4, "156")), ("SPRING_GENERAL_NONLINEAR", "d", [f10(1, 5, 5)], (1, 2, "1057"), (1, 3, "1057")),
        ("JOHNSON_COOK", "S", [f10(1, RO, "8.0E+04", YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 1.0, 1500.0, 20.0, 1.0), f10("4.5E+08")], (2, 8, "298")), ("JOHNSON_COOK", "e", [f10(1, RO, "8.0E+04", YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 1.0, 1500.0, 20.0, 1.0), f10("4.5E+08")], (2, 8, "298"), (3, 1, "594")), ("OGDEN_RUBBER", "S", [f10(1, "1.0E-09", 0.495, 0), f10(0.5), f10(2.0)], (2, 1, "828"), (3, 1, "828"))]


def blanks(run):
    """남긴 재질의 빈 칸 — LS-DYNA 에서는 0(그 칸의 기본값)인데 starter 는 재질에 따라 정해지지 않은 값을 읽는다(검토 F-4 · F-9)."""
    print("U 재질의 빈 칸 · 비면 안 되는 칸")
    base = lambda use: ["*NODE"] + NODES + USES[use] + END + CURVES
    num = lambda l, w=10: [float(x) if x else None for x in (cells(l, w) + [""] * 8)[:8]]
    HF = "*MAT_HILL_FOAM"
    foam = [f10(1, "1.0E-10", 10.0, 0.3), f10(1.0), f10(2.0)]
    full = [[1, 1e-10, 10, .3, 0, 0, 0, 0], [1] + [0] * 7, [2] + [0] * 7]
    rc, o, _ = run(base("S") + [HF] + foam)
    got = [num(l) for l in (o.of(HF) or [[]])[0]]
    check("★177 의 항이 여덟보다 적으면 빈 칸을 0 으로 채운다(그대로면 돌릴 때마다 항의 수가 다르다)", got == full and "빈 칸을 0 으로" in str(run.rep["target_detail"]["rewrites"]), got)
    rc, o, _ = run(base("S") + [HF + "_TITLE", "foam, soft"] + foam)
    b = (o.of(HF + "_TITLE") or [[""]])[0]
    check("★제목이 있어도 · 제목의 글은 그대로", b[0] == "foam, soft" and [num(l) for l in b[1:]] == full, b)
    rc, o, _ = run(base("S") + [HF, "1,1.0E-10,10.0,0.3", "1.0", "2.0"])
    b = (o.of(HF) or [[""]])[0]
    check("★쉼표로 적은 카드도", [[float(x) for x in l.split(",")] if "," in l else num(l) for l in b] == full, b)
    rc, o, _ = run(longer(base("S") + [HF] + foam), head="*KEYWORD LONG=Y")
    b = (o.of(HF) or [[""]])[0]
    check("★LONG 덱은 스무 칸으로", [num(l, 20) for l in b] == full, b)
    rc, o, _ = run(base("S") + [HF, foam[0], "$ alpha", foam[1], foam[2]])
    rc2, o2, _ = run(base("S") + [HF, foam[0] + "   $ density, modulus and a long remark that runs over the empty cells", foam[1], foam[2]])
    check("★줄 끝의 주석이 빈 칸에 걸쳐 있으면 주석을 뗀다", [num(l) for l in o2.of(HF)[0]] == full, o2.of(HF))
    odd = f10(1, "1.0E-10") + "  10.0   0.3"
    rc2, o2, _ = run(base("S") + [HF, odd, foam[1], foam[2]])
    check("★칸이 어긋난 줄은 건드리지 않는다 — 빈 칸이 어디인지 알 수 없다", o2 is not None and o2.of(HF)[0][0] == odd and [num(l) for l in o2.of(HF)[0][1:]] == full[1:], (rc2, o2 and o2.of(HF)))
    check("주석 줄은 건드리지 않는다", "$ alpha\n" in o.raw and [num(l) for l in o.of(HF)[0]] == full, o.raw[-600:])
    for kw, rows in (("*MAT_ELASTIC", [f10(1, RO, YM, 0.3)]), ("*MAT_RIGID", [f10(1, RO, YM, 0.3), f10(1.0, 7, 7), f10(0.0)])):
        rc, o, _ = run(base("S") + [kw] + rows)
        check("%s 은 글자 그대로 — 빈 칸이 0 으로 읽힌다" % kw, o.of(kw) == [rows] and run.rep["target_detail"]["rewrites"] == [], (o.of(kw), run.rep["target_detail"]))

    # 0 도 기본값으로 읽지 않는 칸
    JC, D2, SM, SW, TJ = "*MAT_SIMPLIFIED_JOHNSON_COOK", "*MAT_DAMAGE_2", "*MAT_SPRING_MUSCLE", "*MAT_SPOTWELD", "*MAT_TABULATED_JOHNSON_COOK"
    hard = f10(1, RO, YM, 0.3, 300.0, 1000.0)
    for name, kw, use, rows, r, c, want, word in (
            ("EPSO 가 비면 1.0", JC, "S", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01)], 1, 7, 1.0, "EPSO 1.0"), ("EPSO 가 0 이어도", JC, "S", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 0, 0, 0, 0.0)], 1, 7, 1.0, "EPSO 1.0"),
            ("적은 EPSO 는 그대로", JC, "S", [f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 0, 0, 0, 0.001)], 1, 7, 0.001, None),
            ("105 의 EPSD 가 0 이면 아주 작은 값으로 — 0 이면 손상이 통째로 사라진다", D2, "S", [hard, f10(0.0), f10(0.0, 2.0, 0.4)], 2, 0, 1e-10, "EPSD 1.0e-10"),
            ("105 의 빈 S 는 처음 항복 응력의 1/200", D2, "S", [hard, f10(0.0), f10(0.1, "", 0.4)], 2, 1, 1.5, "S 1.5"), ("105 의 빈 DC 는 0.5", D2, "S", [hard, f10(0.0), f10(0.1, 2.0)], 2, 2, 0.5, "DC 0.5"),
            ("105 의 적은 값은 그대로", D2, "S", [hard, f10(0.0), f10(0.1, 2.0, 0.4)], 2, 0, 0.1, None), ("근육 스프링의 빈 L0 은 1.0", SM, "d", [f10(1, "", 1.0, 2.0)], 0, 1, 1.0, "L0 1.0"),
            ("점용접 솔리드의 빈 EH 는 0 — 「0 이면 E 의 1 %」 는 SIGY 의 글이다(Vol_II 55813)", SW, "S", [f10(1, RO, YM, 0.3, 300.0), f10(0.0)], 0, 5, 0.0, None), ("점용접 보의 EH 도", SW, "w", [f10(1, RO, YM, 0.3, 300.0), f10(0.0)], 0, 5, 0.0, None),
            ("손상이 붙은 점용접도", SW + "_DAMAGE-FAILURE", "S", [f10(1, RO, YM, 0.3, 300.0), f10(0.0)], 0, 5, 0.0, None), ("점용접의 빈 SIGY 도 0 — starter 가 스스로 E 의 1 % 를 쓴다", SW, "S", [f10(1, RO, YM, 0.3), f10(0.0)], 0, 4, 0.0, None), ("적은 EH 는 그대로", SW, "S", [f10(1, RO, YM, 0.3, 300.0, 50.0), f10(0.0)], 0, 5, 50.0, None),
            ("224 의 빈 BETA 는 1.0 — 0 이면 소성 일이 열이 되지 않는다", TJ, "S", [f10(1, RO, YM, 0.3), f10(5, 0, 5)], 0, 6, 1.0, "BETA 1.0"), ("보간만 다른 224 도", TJ + "_LOG_INTERPOLATION", "S", [f10(1, RO, YM, 0.3), f10(5, 0, 5)], 0, 6, 1.0, "BETA 1.0")):
        rc, o, _ = run(base(use) + [kw] + rows + CURVES)
        b = (o.of(kw) or [[]])[0] if o else []
        check("★%s" % name, len(b) > r and num(b[r])[c] == want and (word in run.why(kw) if word else "LS-DYNA 가 그때 쓰는 값" not in run.why(kw)) and run.cls(kw) == "approx", (b, run.why(kw)))
    rc, o, _ = run(base("S") + [D2, hard, f10(0.0), f10(0.1, "", 0.4), f10(0.0, 0.1), f10(250.0, 400.0)])
    check("★105 의 빈 S — 항복을 점(ES)으로 준 덱은 SIGY 로 셈하지 않고 말한다", num(o.of(D2)[0][2])[1] == 0 and run.cls(D2) == "dropped" and "손상 상수(S)가 비어" in run.why(D2), (o.of(D2), run.why(D2)))
    i20 = lambda *v: "".join("%20s" % x for x in v)
    for mark in ("+", " +"):
        rc, o, _ = run(base("S") + [JC + mark, i20(1, RO, YM, 0.3), i20(300.0, 500.0, 0.3, 0.01)])
        b = next((b for k, b in o.blocks if k.startswith(JC)), [])
        check("★폭 표지를 이름에 %s 카드도 채운다" % ("붙여 적은" if mark == "+" else "띄어 적은"), len(b) == 2 and len(b[1].split()) == 8 and float(b[1].split()[7]) == 1 and "EPSO 1.0" in run.why(JC), (b, run.why(JC)))
    rc, o, _ = run(base("S") + [D2, hard, f10(0.0, 0.0, 5), f10(0.1, "", 0.4)])
    check("★105 의 S 가 비었는데 항복을 곡선(LCSS)으로 주면 — 셈할 수 없어 손상이 사라진다고 말한다", run.cls(D2) == "dropped" and "손상 상수(S)" in run.why(D2), run.why(D2))

    rc, o, _ = run(base("S") + [D2, hard, f10(0.0), ""])
    b = (o.of(D2) or [[]])[0]
    check("★셋째 줄이 통째로 비어도 EPSD · S · DC 의 기본값을 적는다", len(b) == 3 and num(b[2])[:3] == [1e-10, 1.5, 0.5] and "DC 0.5" in run.why(D2), (b, run.why(D2)))
    rc, o, _ = run(base("S") + [JC, f10(1, RO, YM, 0.3), f10(300.0, 500.0, 0.3, 0.01, 0, 0, 0, "&nope")] + UNSOLVED)
    check("풀지 못한 변수가 든 칸에는 기본값을 적지 않는다", o is None or (cells(o.of(JC)[0][1])[7] == "&nope" and "EPSO" not in run.why(JC)), (rc, o and o.of(JC), run.why(JC)))
    rc, o, _ = run(base("S") + [JC, f10(1, RO, YM, 0.3), "300.0 500.0   0.3  0.01"])
    check("칸이 어긋난 줄에는 기본값도 적지 않는다", o is None or (o.of(JC)[0][1] == "300.0 500.0   0.3  0.01" and "EPSO" not in run.why(JC)), (rc, o and o.of(JC), run.why(JC)))

    CT = "*MAT_PLASTICITY_COMPRESSION_TENSION"
    for name, given, want in (("압축", (6, 0), (6, 7)), ("인장", (0, 6), (7, 6)), ("양쪽", (6, 5), (6, 5)), ("어느 쪽도 아닌", (0, 0), (0, 0))):
        rc, o, _ = run(base("S") + [CT, f10(1, RO, YM, 0.3), f10(5, 5, *given), f10(0.0)] + CURVES)
        unit = [b for b in o.of("*DEFINE_CURVE") if num(b[0])[0] == 7]
        told = "LCSRC" in run.why(CT) or "LCSRT" in run.why(CT)
        check("%s124 의 속도 배율 — %s에 적으면 %s" % (("★", name, "빈 쪽에 값이 1 인 곡선을 물린다(그대로면 오류 126)") if 7 in want else ("", name, "그대로")), tuple(num(o.of(CT)[0][1])[2:4]) == want and told == (7 in want) == bool(unit) and
              all(float(l.split()[1]) == 1 for b in unit for l in b[1:]), (o.of(CT), unit, run.why(CT)))
    rc, o, _ = run(base("S") + [CT, f10(1, RO, YM, 0.3), f10(5, 5, "&nope", 6), f10(0.0)] + CURVES + UNSOLVED)
    check("124 의 LCSRC 를 풀지 못하면 갈아 적지 않는다", cells(o.of(CT)[0][1])[2:4] == ["&nope", "6"], o.of(CT))

    # 매뉴얼에 기본값이 없는 칸 — 카드는 남기고 어느 칸 때문에 멈추는지 말한다
    for name, use, rows, *spots in NEED:
        kw = "*MAT_" + name
        rc, o, _ = run(base(use) + [kw] + rows)
        bad = [] if rc in (0, 3) and "덱 결함" not in run.why(kw) else [("다 적은 것", rc, run.why(kw))]
        for r, c, code in spots:
            for v in ("", "0"):
                cut = list(rows)
                f = (cells(cut[r - 1]) + [""] * 8)[:8]
                f[c - 1] = v
                cut[r - 1] = f10(*f)
                rc, o, _ = run(base(use) + [kw] + cut)
                if rc != 3 or run.cls(kw) != "dropped" or "덱 결함" not in run.why(kw) or code not in run.why(kw) or not o.of(kw):
                    bad.append((r, c, v, rc, run.cls(kw), run.why(kw)))
        check("★%s — 비면 안 되는 칸 %s 이 비었거나 0 이면 말하고, 다 적으면 말하지 않는다" % (name, ", ".join("%d-%d" % x[:2] for x in spots)), not bad, bad[:2])
    rc, o, _ = run(base("S") + ["*MAT_SHAPE_MEMORY", f10(1, RO, "6.0E+04", 0.3), f10(500.0, -5, -6, 200.0, 0.05)] + CURVES)
    w = run.why("*MAT_SHAPE_MEMORY")
    check("★곡선 번호로 준 음수 칸을 0 이라 하지 않는다", "SIG_ASF 에 음수(-5)" in w and "SIG_SAS 에 음수(-6)" in w and "0 이라" not in w and run.cls("*MAT_SHAPE_MEMORY") == "dropped", w)
    bad = []
    for name, use, rows, *_ in NEED:
        kw = "*MAT_" + name
        if use == "w":
            continue
        f = (cells(rows[0]) + [""] * 8)[:8]
        f[1] = ""
        rc, o, _ = run(base(use) + [kw, f10(*f)] + rows[1:])
        if ("683" in run.why(kw)) != (not name.startswith("SPRING")):
            bad.append((name, rc, run.why(kw)))
    check("★밀도(RO)가 비면 오류 683 을 말한다 — 이산 스프링의 둘째 칸은 밀도가 아니다", not bad, bad[:2])
    for kw, code in (("*MAT_LINEAR_ELASTIC_DISCRETE_BEAM", "1871"), ("*MAT_CABLE_DISCRETE_BEAM", "683")):
        rc, o, _ = run(base("b") + [kw, f10(1, "", 100.0)])
        check("이산 보의 재질도 밀도가 있어야 한다(%s — 오류 %s)" % (kw, code), "밀도(RO)" in run.why(kw) and "오류 " + code in run.why(kw), run.why(kw))
    for name, use, tail in (("변형률 속도 · 열을 쓰지 않는", "e", (0.0, 0.0)), ("상태식 없이 열 무름을 주는", "S", (0.0, 1.0, 1500.0, 20.0))):
        rc, o, _ = run(base(use) + ["*MAT_JOHNSON_COOK", f10(1, RO, "8.0E+04", YM, 0.3), f10(300.0, 500.0, 0.3, *tail), f10(0.0)])
        check("%s 존슨-쿡은 EPS0 · CP 가 비어도 멈추지 않는다" % name, o is not None and "덱 결함" not in run.why("*MAT_JOHNSON_COOK"), run.why("*MAT_JOHNSON_COOK"))
    rc, o, _ = run(base("S") + ["*MAT_SPOTWELD", f10(1, RO, "", 0.3, 300.0), f10(0.0)])
    check("점용접 솔리드의 E 가 비면 starter 는 멈추지 않는다 — 멈춘다고 하지 않는다", "오류 156" not in run.why("*MAT_SPOTWELD") and "EH" not in run.why("*MAT_SPOTWELD"), run.why("*MAT_SPOTWELD"))
    rc, o, _ = run(base("S") + ["*MAT_LOW_DENSITY_FOAM", f10(1, "5.0E-11", 30.0, "&nope")] + UNSOLVED)
    check("풀지 못한 변수가 든 칸을 빈 칸이라 하지 않는다", "덱 결함" not in run.why("*MAT_LOW_DENSITY_FOAM"), (rc, run.why("*MAT_LOW_DENSITY_FOAM")))

    # 멈추는 쓰임 — 탄성으로 바꿀 값이 없는 재질이라 쓰지 않는다
    for name, rows, word in (("HILL_FOAM", [f10(1, "1.0E-10", 10.0, 0.3, 0, 5), f10(0.0), f10(0.0)], "LCID"), ("FU_CHANG_FOAM", [f10(1, "5.0E-11", 30.0, 0.0, 1.0, 0.0, 0.1), f10(0.0)], "TBID"), ("KELVIN-MAXWELL_VISCOELASTIC", [f10(1, "1.0E-09", 2000.0, 10.0)], "GI")):
        rc, o, rep = run(base("S") + ["*MAT_" + name] + rows)
        check("★%s — starter 가 멈추는 쓰임(%s)이면 쓰지 않고 까닭을 말한다" % (name, word), rc == 1 and o is None and word in rep["error"], (rc, rep.get("error")))


def rubbers(run):
    """시험 곡선으로 준 고무(027 · 077 · 181 · 183) · 상수의 꼴 · 폼(177 · 073) — starter 가 말없이 다르게 읽는 자리."""
    print("U2 고무의 꼴")
    base = ["*NODE"] + NODES + USES["S"] + END + ["*DEFINE_CURVE", f10(5)] + ["%20g%20g" % q for q in ((-0.5, -8), (0, 0), (1, 6), (2, 9))]
    num = lambda l, w=10: [float(x) if x and x[0] != "&" else 0.0 for x in (cells(l, w) + [""] * 8)[:8]]
    pts = lambda b: [tuple(num(l, 20)[:2]) for l in b[1:]]
    M, O, H = "*MAT_MOONEY-RIVLIN_RUBBER", "*MAT_OGDEN_RUBBER", "*MAT_HYPERELASTIC_RUBBER"

    def one(kw, *rows, deck=base, **opt):
        rc, o, rep = run(deck + [kw] + list(rows), **opt)
        return rc, [num(l) for l in (o.of(kw) or [[]])[0]] if o else [], {int(num(b[0])[0]): b for b in o.of("*DEFINE_CURVE")} if o else {}

    # 027 — 시편 치수(SGL · SW · ST)는 읽히지 않는다
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(2.0, 2.0, 3.0, 5))
    check("★027 의 힘 곡선은 시편 치수로 나눈 새 곡선으로 — 그대로면 힘이 응력으로 읽힌다(단면적 6 이면 여섯 배)", rc == 3 and r[1][:4] == [1, 1, 1, 6] and pts(c.get(6, [""])) == [(-0.25, -8 / 6), (0, 0), (0.5, 1), (1, 1.5)] and len(c) == 2, (r, c))
    check("★고친 것을 말한다 · 덱의 곡선은 그대로 둔다", "시편 치수" in run.why(M) and "곡선 6" in run.why(M) and pts(c[5]) == [(-0.5, -8), (0, 0), (1, 6), (2, 9)], run.why(M))
    check("시험 곡선이 있으면 A + B 를 보지 않는다", run.cls(M) == "approx" and "828" not in run.why(M), run.why(M))
    check("★시험 곡선의 상수는 starter 가 맞춘다고 말한다 — 맞추지 못하면 오류 901 이다", "LAW69" in run.why(M) and "901" in run.why(M), run.why(M))
    for name, dims in (("1 인", (1.0, 1.0, 1.0)), ("0 인", (0.0, 0.0, 0.0)), ("단면적이 1 인", (1.0, 2.0, 0.5))):
        rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(*dims, 5))
        check("시편 치수가 %s 027 은 곡선을 새로 짓지 않는다" % name, r[1][3] == 5 and list(c) == [5] and "시편 치수" not in run.why(M), (r, list(c), run.why(M)))
    scaled = base[:base.index("*DEFINE_CURVE")] + ["*DEFINE_CURVE", f10(5, 0, 2.0, 3.0)] + ["%20g%20g" % q for q in ((-0.25, -4), (0, 0), (0.5, 2))]
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(1.0, 2.0, 3.0, 5), deck=scaled)
    check("★곡선의 배율(SFA · SFO)까지 셈해 나눈다", pts(c.get(6, [""])) == [(-0.5, -2), (0, 0), (1, 1)] and num(c[6][0])[:4] == [6, 0, 0, 0], c)
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(1.0, -2.0, 3.0, 5))
    check("★치수가 음수면 나누지 못했다고 말한다", run.cls(M) == "dropped" and "시편 치수" in run.why(M) and list(c) == [5], (run.cls(M), run.why(M)))
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49), f10(1.0, "&nope", 3.0, 5), deck=base + UNSOLVED)
    check("★치수를 풀지 못해도 — 1 로 짐작해 나누지 않는다", run.cls(M) == "dropped" and "시편 치수" in run.why(M) and list(c) == [5], (run.cls(M), run.why(M)))
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(2.0, 2.0, 3.0, -5))
    check("★곡선 번호가 음수면 빈 곡선을 짓지 않고 그 번호 때문에 멈춘다고 말한다", list(c) == [5] and run.cls(M) == "dropped" and "LCID 에 음수(-5)" in run.why(M), (list(c), run.why(M)))
    titled = base[:base.index("*DEFINE_CURVE")] + ["*DEFINE_CURVE_TITLE", "pull"] + base[base.index("*DEFINE_CURVE") + 1:]
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(2.0, 2.0, 3.0, 5), deck=titled)
    check("제목이 있는 곡선도 나눈다", r[1][3] == 6 and pts(c.get(6, [""]))[2] == (0.5, 1), (r, c))
    rc, r, c = one(M, f10(9, "1.0E-09", 0.49, 0.0, 0.0), f10(2.0, 2.0, 3.0, 77), deck=base + ["*MAT_ELASTIC", f10(1, "1.0E-09", 10.0, 0.3)])
    check("쓰는 파트가 없는 027 의 곡선이 덱에 없으면 빈 곡선을 짓지 않는다", rc == 3 and list(c) == [5] and "곡선 77" in run.why(M), (list(c), run.why(M)))
    wide = [longer(x) for x in (base + [M, f10(1, "1.0E-09", 0.49, 0.0, 0.0), f10(1.0, 2.0, 3.0, 5)],)][0]
    rc, o, _ = run(wide, head="*KEYWORD LONG=Y")
    b = {int(num(x[0], 20)[0]): x for x in o.of("*DEFINE_CURVE")}
    check("★LONG 덱에서도", num(o.of(M)[0][1], 20)[:4] == [1, 1, 1, 6] and pts(b[6])[2] == (1, 1), (o.of(M), b))
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.5, 0.1), f10(1.0, 2.0, 3.0, 0))
    check("상수로 적은 027 은 말할 것이 없다", rc == 3 and "LAW69 —" not in run.why(M) and "901" not in run.why(M) and run.cls(M) == "approx" and list(c) == [5], run.why(M))
    rc, r, c = one(M, f10(1, "1.0E-09", 0.49, 0.2, -0.2), f10(0.0))
    check("★027 의 A + B 가 0 이면 오류 828 을 말한다", run.cls(M) == "dropped" and "828" in run.why(M), run.why(M))
    for kw, rows in ((M, [f10(1, "1.0E-09", 0.49, "&nope", 0.0), f10(0.0)]), (O, [f10(1, "1.0E-09", 0.49, 0), f10("&nope"), f10(1.3)]), (H, [f10(1, "1.0E-09", 0.49, 0), f10("&nope", 0.0)])):
        one(kw, *rows, deck=base + UNSOLVED)
        check("%s 의 상수를 풀지 못하면 0 이라 하지 않는다" % kw, "덱 결함" not in run.why(kw), run.why(kw))
    for kw, rows in ((M, [f10(1, "1.0E-09", 0.49), f10(1.0, 1.0, 1.0, 77)]), (O, [f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 77, 1)]), (H, [f10(1, "1.0E-09", -0.49, 1), f10(0.0), f10(1.0, 1.0, 1.0, 77)])):
        rc, o, rep = run(base + [kw] + rows)
        check("★%s — 시험 곡선이 덱에 없으면 쓰지 않고 말한다(그대로면 오류 828 · 894)" % kw, rc == 1 and o is None and "곡선 77" in rep["error"], (rc, rep.get("error")))
    for kw in (O, H):
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 0))
        check("★%s — 시험 곡선 번호가 비면 오류 894 를 말한다" % kw, rc == 1 or (run.cls(kw) == "dropped" and "894" in run.why(kw)), (rc, run.why(kw) if rc != 1 else ""))

    # 077 — 치수 0 · N · DATA
    for kw, data in ((O, 1.0), (H, 0.0)):
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 2), f10(0.0, 2.0, "", 5, data))
        check("★%s 의 시편 치수 0 은 1 로 — 그대로면 상수를 맞추지 못하거나 starter 가 돌아오지 않는다" % kw, r[1][:4] == [1, 2, 1, 5] and "SGL" in run.why(kw) and "ST" in run.why(kw) and run.cls(kw) == "approx", (r, run.why(kw)))
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 2), f10(3.0, 2.0, 4.0, 5, data))
        check("적은 치수는 그대로 — 077 은 읽는다", r[1][:4] == [3, 2, 4, 5] and "시편 치수" not in run.why(kw), (r, run.why(kw)))
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 2), f10(1.0, -2.0, 1.0, 5, data))
        check("★%s 의 음수 치수는 덱 결함이라고 말한다" % kw, run.cls(kw) == "dropped" and "시편 치수" in run.why(kw), run.why(kw))
        rc, o, _ = run(base + UNSOLVED + [kw, f10(1, "1.0E-09", 0.49, 2), f10(1.0, "&nope", 1.0, "&nope", data)])
        b = cells(o.of(kw)[0][1])
        check("%s 의 치수와 곡선 번호를 풀지 못하면 글자를 두고 0 이라 하지 않는다" % kw, b[1] == b[3] == "&nope" and "시편 치수" not in run.why(kw) and "894" not in run.why(kw), (b, run.why(kw)))
    for n, want in ((5, 5), (6, 5), (8, 5)):
        rc, r, c = one(O, f10(1, "1.0E-09", 0.49, n), f10(1.0, 1.0, 1.0, 5, 1))
        check("%s077_O 의 항 %d 개 — starter 는 여섯 쌍부터 곡선과 딴판인 상수를 낸다(재 봄)" % ("★" if n > 5 else "", n), r[0][3] == want and ("N 5" in run.why(O)) == (n > 5), (r, run.why(O)))
    check("성한 077_O 는 글자 그대로 — DATA 1 은 고칠 것이 없다", one(O, f10(1, "1.0E-09", 0.49, 5), f10(1.0, 1.0, 1.0, 5, 1))[1][1][4] == 1 and "DATA" not in run.why(O), run.why(O))
    check("077_H 의 N 은 건드리지 않는다", one(H, f10(1, "1.0E-09", 0.49, 6), f10(1.0, 1.0, 1.0, 5))[1][0][3] == 6 and "N 5" not in run.why(H), run.why(H))
    rc, r, c = one(H, f10(1, "1.0E-09", 0.49, 1), f10(1.0, 1.0, 1.0, 5, 1.0))
    check("★077_H 의 DATA 는 0(단축)뿐이다 — 1 이면 starter 가 다른 식을 맞춘다", r[1][4] == 0 and "DATA" in run.why(H), (r, run.why(H)))
    for data in (2.0, 3.0):
        rc, o, rep = run(base + [O, f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 5, data)])
        check("★077_O 의 DATA %g(이축 · 순수 전단)는 받지 못한다 — starter 는 단축으로 읽거나 멈춘다" % data, rc == 1 and o is None and "DATA %g" % data in rep["error"], (rc, rep.get("error")))
    rc, r, c = one(O, f10(1, "1.0E-09", -0.49, 2), f10(0.0, 5, 0, 1.0), f10(1.0, 1.0, 1.0, 5, 2.0))
    check("★이축 곡선을 함께 주면 LCID1 은 단축이다 — DATA 를 1 로 적고 이축 곡선은 읽히지 않는다고 말한다", len(r) == 2 and r[1][3:5] == [5, 1] and run.cls(O) == "dropped" and "LCBI 5" in run.why(O) and "WBI 1" in run.why(O), (r, run.why(O)))
    rc, o, rep = run(base + [O, f10(1, "1.0E-09", 0.49, -1), f10(5), f10(5)])
    check("★077_O 의 N -1(온도 곡선)은 받지 못한다", rc == 1 and o is None and "N -1" in rep["error"], (rc, rep.get("error")))
    rc, o, rep = run(base + [H, f10(1, "1.0E-09", 0.49, 0), f10(5, 5, 0, 0, 0, 0, 1.0)])
    check("★077_H 의 THERML — 상수 칸이 곡선 번호다. starter 는 번호를 상수로 읽는다", rc == 1 and o is None and "THERML" in rep["error"], (rc, rep.get("error")))
    rc, o, rep = run(base + [H, f10(1, "1.0E-09", -0.49, 0), f10(0.0), f10(5, 5, 0, 0, 0, 0, 1.0)])
    check("★PR 이 음수면 THERML 은 셋째 줄에 있다", rc == 1 and o is None and "THERML" in rep["error"], (rc, rep.get("error")))
    rc, r, c = one(O, f10(1, "1.0E-09", 0.49, 0), f10(*[7.0] * 8), f10(*[1.0] * 8))
    check("077_O 의 여덟 항 상수 — MU4 · MU5 · MU7 을 LCID1 · DATA · THERML 로 읽지 않는다", rc == 3 and run.cls(O) == "approx" and r[1] == [7.0] * 8, (rc, r))

    # 077 — PR < 0 의 둘째 줄 · 점성 · 이완 곡선
    pairs = {O: [f10(0.63, 0.0012), f10(1.3, 5.0)], H: [f10(0.5, 0.1)]}
    for kw, k in pairs.items():
        rc, r, c = one(kw, f10(1, "1.0E-09", -0.4995, 0), f10(9, 0, 0, 0, 0, 0.01), *k)
        check("★%s 의 음수 PR — 양수로 적고 둘째 줄을 뺀다(077_H 는 0.495 로 읽힌다)" % kw, len(r) == 1 + len(k) and r[0][2] == 0.4995 and r[1][0] in (0.63, 0.5), r)
        check("★뺀 줄의 칸을 말한다 · 덱 결함이라 하지 않는다", run.cls(kw) == "dropped" and "TBHYS 9" in run.why(kw) and "D1 0.01" in run.why(kw) and "덱 결함" not in run.why(kw), run.why(kw))
        check("D1 이 있으면 부피 탄성 계수를 PR 로 셈한다고 말한다", "D1 대신 PR" in run.why(kw), run.why(kw))
        rc, r, c = one(kw, f10(1, "1.0E-09", -0.4995, 0), f10(9, 0, 0, 0, 0, 0, 0.02), *k)
        check("D1 이 없으면 그 말은 하지 않는다 · 둘째 줄의 D2 는 THERML 이 아니다", rc == 3 and "D2 0.02" in run.why(kw) and "D1 대신" not in run.why(kw), (rc, run.why(kw)))
        rc, r, c = one(kw, f10(1, "1.0E-09", -0.49, 0), f10(0.0), *k)
        check("둘째 줄이 비었으면 잃은 것이 없다", run.cls(kw) == "approx" and r[0][2] == 0.49 and len(r) == 1 + len(k), (r, run.why(kw)))
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 0), *k)
        check("양수 PR 은 글자 그대로", run.cls(kw) == "approx" and r[0][2] == 0.49 and len(r) == 1 + len(k) and "PR" not in run.why(kw), (r, run.why(kw)))
    for name, rows in (("상수", [f10(1, "1.0E-09", 0.49, 0)] + pairs[O]), ("시험 곡선", [f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 5, 1)]), ("음수 PR", [f10(1, "1.0E-09", -0.49, 0), f10(0.0)] + pairs[O])):
        one(O, *rows, f10(0.0, 0.0), f10(2.0, 10.0))
        check("★077_O 의 점성 항은 읽히지 않는다(%s)" % name, run.cls(O) == "dropped" and "Gi 2" in run.why(O), run.why(O))
    one(O, f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 5, 1), f10(3.0, 10.0))
    check("★시험 곡선 바로 뒤의 점성 항도", run.cls(O) == "dropped" and "Gi 3" in run.why(O), run.why(O))
    one(H, f10(1, "1.0E-09", 0.49, 0), *pairs[H], f10(2.0, 10.0), f10(1.0, 5.0, 0.0, 0.0, 1))
    check("077_H 의 VFLAG 는 첫 점성 줄에서만 읽는다", run.cls(H) == "approx" and "VFLAG" not in run.why(H), run.why(H))
    rc, r, c = one(H, f10(1, "1.0E-09", 0.49, 0), *pairs[H], f10(2.0, 10.0, 0.0, 0.0, 0.0))
    one(O, f10(1, "1.0E-09", 0.49, 0), *pairs[O], f10(0.0, 10.0))
    one_o = run.cls(O) == "approx" and "BETAi" not in run.why(O)
    one(H, f10(1, "1.0E-09", 0.49, 0), *pairs[H], f10(2.0, 10.0, 0.0, 0.5))
    check("크기(Gi · Gj)가 0 인 항은 잃은 것이 없다", one_o and run.cls(H) == "approx" and "SIGFj" not in run.why(H), (run.why(O), run.why(H)))
    rc, r, c = one(H, f10(1, "1.0E-09", 0.49, 0), *pairs[H], f10(2.0, 10.0, 0.0, 0.0, 0.0))
    check("077_H 의 점성 항은 읽힌다", run.cls(H) == "approx" and r[2][:2] == [2, 10] and "Gi" not in run.why(H), run.why(H))
    rc, r, c = one(H, f10(1, "1.0E-09", 0.49, 0, 0, 500.0, 1.0, 1.0), *pairs[H], f10(2.0, 10.0, 5.0, 0.5, 1))
    check("★077_H 의 읽지 않는 칸 — G · SIGF · REF · Gj · SIGFj · VFLAG", all(x in run.why(H) for x in ("G 500", "SIGF 1", "REF 1", "Gj 5", "SIGFj 0.5", "VFLAG 1")) and run.cls(H) == "dropped", run.why(H))
    for kw in (O, H):
        rc, r, c = one(kw, f10(1, "1.0E-09", 0.49, 2), f10(1.0, 1.0, 1.0, 5, 0.0, 5, 0.1))
        check("★%s 의 이완 곡선(LCID2)은 읽히지 않는다" % kw, run.cls(kw) == "dropped" and "LCID2 5" in run.why(kw), run.why(kw))
    one(H, f10(1, "1.0E-09", 0.49, 2), f10(0.0, 0.0, 0.0, 5))
    check("시험 곡선으로 준 077_H 의 치수를 C10 · C01 로 읽지 않는다", run.cls(H) == "approx" and "C10" not in run.why(H), run.why(H))
    one(H, f10(1, "1.0E-09", 0.49, 0), f10(0.2, -0.2, 0.0, 0.5))
    check("★077_H 의 C10 + C01 이 0 이면 말한다 — 강성이 수가 아닌 값(NaN)이 되는데 오류가 없다", run.cls(H) == "dropped" and "C10" in run.why(H) and "덱 결함" in run.why(H), run.why(H))
    rc, o, _ = run(base + [O + "_TITLE", "seal", "1,1.0E-09,-.49,0", "9", "0.63", "1.3"])
    b = (o.of(O + "_TITLE") or [[]])[0]
    check("★제목이 있고 쉼표로 적은 카드도", len(b) == 4 and b[0] == "seal" and num(b[1])[:4] == [1, 1e-9, 0.49, 0] and "TBHYS 9" in run.why(O + "_TITLE"), (b, run.why(O + "_TITLE")))

    for num_kw, rows, word in (("*MAT_027", [f10(1, "1.0E-09", 0.49), f10(1.0, 2.0, 3.0, 5)], "시편 치수"), ("*MAT_077_O", [f10(1, "1.0E-09", -0.49, 0), f10(9)] + pairs[O], "TBHYS 9"), ("*MAT_077_H", [f10(1, "1.0E-09", 0.49, 1), f10(1.0, 1.0, 1.0, 5, 1.0)], "DATA 1")):
        one(num_kw, *rows)
        check("★숫자 이름(%s)도 같다" % num_kw, word in run.why(num_kw), run.why(num_kw))

    # 181 · 183 — 치수 0 이면 강성이 NaN 이 되는데 오류가 없다
    S, D = "*MAT_SIMPLIFIED_RUBBER/FOAM", "*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE"
    for kw, tail in ((S, [f10(0.0)]), (D, [f10(5)])):
        rc, r, c = one(kw, f10(1, "1.0E-09", 2000.0), f10(1.0, 0.0, "", 5), *tail)
        check("★%s 의 시편 치수 0 은 1 로" % kw, r[1][:4] == [1, 1, 1, 5] and "SW" in run.why(kw) and "ST" in run.why(kw) and "SGL" not in run.why(kw), (r, run.why(kw)))
        one(kw, f10(1, "1.0E-09", 2000.0), f10(1.0, 2.0, 3.0, 5), *tail)
        check("적은 치수는 그대로", "시편 치수" not in run.why(kw) and run.cls(kw) == "approx", run.why(kw))
    one(D, f10(1, "1.0E-09", 2000.0, 0.2, 500.0, 1.5), f10(1.0, 1.0, 1.0, 5, -1.0, 1.0, 2.0), f10(5, 1.0))
    check("★183 의 읽지 않는 칸", all(x in run.why(D) for x in ("MU 0.2", "G 500", "SIGF 1.5", "TENSION -1", "RTYPE 1", "AVGOPT 2", "REF 1")), run.why(D))
    for name, card, told in (("없는", (0, 0.1, 5.0), True), ("있는", (5, 0.1, 5.0), False), ("없고 HU 가 1 인", (0, 1.0, 5.0), False)):
        one(S, f10(1, "1.0E-09", 2000.0), f10(1.0, 1.0, 1.0, 5), f10(*card))
        check("%s되돌림 곡선이 %s 181 의 HU — 되돌릴 때의 에너지 손실" % ("★" if told else "", name), ("HU 0.1" in run.why(S) and "SHAPE 5" in run.why(S) and run.cls(S) == "dropped") if told else ("HU" not in run.why(S) and run.cls(S) == "approx"), run.why(S))

    one(S, f10(1, "1.0E-09", 2000.0), f10(1.0, 1.0, 1.0, 5), f10("&nope", 0.1, 5.0), deck=base + UNSOLVED)
    check("되돌림 곡선의 번호를 풀지 못하면 HU 를 말하지 않는다", "HU" not in run.why(S), run.why(S))
    for kw, tail in ((S, [f10(0.0)]), (D, [f10(5)])):
        for km, told in ((2000.0, False), (0.5, True)):
            one(kw, f10(1, "1.0E-09", km), f10(1.0, 1.0, 1.0, 5), *tail)
            check("%s%s 의 KM %g — 곡선에 견줘 작으면 starter 가 올린다(경고 3109)" % ("★" if told and kw == D else "", kw, km), ("3109" in run.why(kw)) == told, run.why(kw))
    one(D, f10(1, "1.0E-09", 2000.0), f10(1.0, 1.0, 1.0, 5, 0.0, 0.0, 0.0, 0.2), f10(0, 0.1, 0.0))
    check("183 의 줄을 181 의 칸(PR · HU)으로 읽지 않는다", "PR" not in run.why(D) and "HU" not in run.why(D), run.why(D))
    for visco, flag, told in ((1.0, 1, True), (1.0, 0, False), (0.0, 1, False)):
        one(S, f10(1, "1.0E-09", 2000.0), f10(1.0, 1.0, 1.0, 5), f10(0, 0, 0, 0.1, visco), f10(2.0, 10.0, flag))
        check("%s181 의 VFLAG %d(VISCO %g) — 읽히지 않는다 · STOL 도" % ("★" if told else "", flag, visco), ("VFLAG 1" in run.why(S)) == told == (run.cls(S) == "dropped") and "STOL 0.1" in run.why(S), run.why(S))

    # 177 · 073
    HF, VF = "*MAT_HILL_FOAM", "*MAT_LOW_DENSITY_VISCOUS_FOAM"
    for name, c, b, word in (("C 가 모두 0", (0.0,), (2.0,), "559"), ("B 가 0 인 항", (1.0,), (0.0,), "지수"), ("C · B 의 합이 음수", (1.0, -3.0), (2.0, 1.0), "846"), ("성한 짝", (1.0,), (2.0,), None), ("둘 다 음수", (-1.0,), (-2.0,), None)):
        one(HF, f10(1, "1.0E-10", 10.0, 0.3), f10(*c), f10(*b))
        check("%s177 의 %s — %s" % ("★" if word else "", name, "멈추거나 죽는다고 말한다" if word else "말할 것이 없다"), (word in run.why(HF) and "덱 결함" in run.why(HF)) if word else run.cls(HF) == "approx" and "덱 결함" not in run.why(HF), run.why(HF))
    one(HF, f10(1, "1.0E-10", -10.0, 0.3), f10(0.0), f10(2.0))
    check("177 에는 077 처럼 음수로 줄이 느는 칸이 없다", "559" in run.why(HF), run.why(HF))
    one(HF, f10(1, "1.0E-10", 10.0, 0.3, 0.1, 0, 0, 5), f10(1.0), f10(2.0), f10(1.5, 2.5))
    check("★177 의 읽지 않는 칸", all(x in run.why(HF) for x in ("MU 0.1", "LCSR 5", "R 1.5", "M 2.5")), run.why(HF))
    curve = ["*DEFINE_CURVE", f10(8), "%20g%20g" % (0, 0), "%20g%20g" % (0.5, 9)]
    for name, g, beta, told in (("0", 1.0, 0.0, True), ("적은", 1.0, 10.0, False), ("0 이고 크기(Gi)도 0", 0.0, 0.0, False)):
        one(VF, f10(1, "5.0E-11", 30.0, 8), f10(1.0), f10(1.0, 10.0), f10(g, beta), deck=base + curve)
        check("%s073 의 감쇠 상수(BETAi)가 %s 항" % ("★" if told else "", name), ("2026" in run.why(VF) and "BETAi" in run.why(VF)) == told, run.why(VF))
    one(VF, f10(1, "5.0E-11", 30.0, 8, 2.0, 0.5, 0.1), f10(1.0, 1.0, 1.0, 500.0), f10(1.0, 10.0, 1.0), deck=base + curve)
    check("★073 의 읽지 않는 칸", all(x in run.why(VF) for x in ("TC 2", "BETA 0.1", "FAIL 1", "BVFLAG 1", "KCON 500", "REF 1")), run.why(VF))


def remarks(run):
    """카드 줄 끝의 주석 — 80 칸 안의 `$` 는 starter 가 수로 읽으려다 멈추고(오류 100104), 칸 뒤의 주석은 그 안의 쉼표가 칸 구분으로 읽혀 카드가 깨졌다."""
    print("U3 줄 끝의 주석")
    skin = ["*PART_COMPOSITE", "ply $1", f10(5, 2, 0.8333), f10(4, 0.5, 0.0, 0, 4, 0.7, 30.0, 0), "*ELEMENT_SHELL", el(51, 5, 1, 2, 3, 4), "*MAT_PIECEWISE_LINEAR_PLASTICITY_TITLE", "steel $2", f10(4, "2.7E-09", "7.0E+04", 0.33, 200.0), f10(0.0), f10(0.0), f10(0.0)]
    tet = ["*NODE"] + [node(61 + i, *c) for i, c in enumerate(((9, 0, 0), (10, 0, 0), (9, 1, 0), (9, 0, 1), (9.5, 0, 0), (9.5, .5, 0), (9, .5, 0), (9.5, 0, .5), (9, .5, .5), (9, 0, .5)))] + ["*PART", "tet $3", f10(6, 6, 1), "*SECTION_SOLID", f10(6, 16), "*ELEMENT_SOLID", el(61, 6), el(*range(61, 71))]
    deck = BASE + skin + tet + ["*SET_NODE_LIST", f10(5), f10(1, 2, 3, 4), "*DEFINE_CURVE", f10(3), "%20g%20g" % (0, 0), "%20g%20g" % (0.2, 1), "*LOAD_NODE_SET", f10(5, 3, 3, 1.0), "*CONTACT_AUTOMATIC_SINGLE_SURFACE_ID", f10(7) + "self $4", f10(0, 0, 5, 5), f10(0.1), f10(1.0, 1.0)]
    titles = ("block", "ply $1", "steel $2", "tet $3", f10(7) + "self $4")
    add = lambda text, wide: [l if l[:1] == "*" or l in titles else l.ljust(80 if wide else 0) + text for l in deck]
    values = lambda o: [(k, [[x for x in l.split()] for l in b if l.strip()]) for k, b in o.blocks]
    want = values(run(deck)[1])
    for name, text, wide in (("칸 안에 든", " $ remark", False), ("칸 뒤에 있는", " $ remark", True), ("쉼표가 든 칸 뒤의", " $ see a, b, c", True)):
        rc, o, _ = run(add(text, wide))
        got = values(o) if o else []
        check("★%s 주석 — 주석이 없는 덱과 같은 카드를 낸다" % name, rc == 3 and got == want and not any("remark" in l or "see a" in l for l in o.raw.split("\n")) and all(t in o.raw for t in titles), [(a, b) for a, b in zip(got, want) if a != b][:2])
    rc, o, _ = run(BASE + ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", " " * 80 + "$ all", f10(0.1), f10(2.0, 3.0)])
    got = o.raw.split("*CONTACT_AUTOMATIC_SINGLE_SURFACE\n")[1].split("\n")[:2] if o else []
    check("★빈 카드 줄에 달린 주석 — 줄 전체를 주석으로 보지 않는다", [l.strip() for l in got] == ["", "0.1"], got)


def named_away(run):
    print("U 이름 묶음으로 지우던 카드 — starter 가 읽는 것은 남긴다")
    def one(kw, *rows, extra=(), base=BASE):
        rc, o, _ = run(base + list(extra) + [kw] + list(rows))
        return rc, o.of(kw) if o else None, run.cls(kw), run.why(kw), o
    curve = ["*DEFINE_CURVE", f10(5), "%20g%20g" % (0, 1), "%20g%20g" % (1, 1)]
    held = ["*SET_NODE_LIST", f10(3), f10(1, 2, 3, 4)]

    # 회전 하중 — 엔진은 어느 카드든 국소 Z 축으로 돈다(재 봄 2026-12-23). 회전 중심은 CID 가 있으면 읽지 않고, 벡터로 적은 좌표계의 축은 잃는다.
    # 그 밖은 Z 축이 도는 축이고 원점이 회전 중심인 좌표계를 새로 지어 _RZ 로 적는다(2026-12-26 — 축 · 중심 · 좌표계 아홉 가지가 엔진에서 손식과 0.05 % 안에서 맞았다)
    num = lambda x: float(x) if x.strip() else 0.0
    def turned(got, n):                                 # 낸 _RZ 가 쓰는 좌표계 — (원점, Z 축) · 카드의 회전 중심
        o = got[4]
        c = cells(o.of("*LOAD_BODY_RZ")[n][0]) + [""] * 8
        cid = int(c[6] or 0)
        for cards in o.of("*DEFINE_COORDINATE_SYSTEM"):
            w = 20 if len(cards[0]) > 90 else 10
            a, b = ([num(l[k:k + w]) for k in range(0, len(l), w)] for l in cards[:2])
            if int(a[0]) != cid: continue
            x, y = [a[4 + k] - a[1 + k] for k in range(3)], [b[k] - a[1 + k] for k in range(3)]
            z = [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]
            s = sum(v * v for v in z) ** .5
            return [round(v, 5) + 0.0 for v in a[1:4]], [round(v / s, 5) + 0.0 for v in z], [num(v) for v in c[3:6]], [num(v) for v in c[:2]]
        return cid
    row = f10(5, 2.0, 0, 3.0, 4.0, 5.0)
    got = one("*LOAD_BODY_RZ", row, extra=curve)
    check("★LOAD_BODY_RZ 는 그대로 둔다", got[1:3] == ([[row]], "exact"), got[:4])
    for ax, z in (("X", [1.0, 0.0, 0.0]), ("Y", [0.0, 1.0, 0.0])):
        got = one("*LOAD_BODY_R" + ax, row, extra=curve)
        at = turned(got, 0) if got[4] and got[4].of("*LOAD_BODY_RZ") else None
        check("★LOAD_BODY_R%s 는 그 축이 Z 축이고 원점이 회전 중심인 좌표계의 _RZ 가 된다" % ax, not got[1] and got[2] == "exact" and "Z 축으로 돌린다" in got[3] and at == ([3.0, 4.0, 5.0], z, [0.0] * 3, [5.0, 2.0]), (got[:4], at))
    axes = {"system": ["*DEFINE_COORDINATE_SYSTEM", f10(7, 1.0, 0.0, 0.0, 2.0, 0.0, 0.0), f10(1.0, 1.0, 0.0)], "vector": ["*DEFINE_COORDINATE_VECTOR", f10(7, 1.0, 0.0, 0.0, 0.0, 1.0, 0.0)]}
    turn = f10(5, 2.0, 0, 0.0, 0.0, 0.0, 7)
    got = one("*LOAD_BODY_RZ", turn, extra=curve + axes["system"])
    check("★LOAD_BODY_RZ — 좌표계의 원점과 축은 읽힌다", got[1:3] == ([[turn]], "exact"), got[:4])
    got = one("*LOAD_BODY_RZ", f10(5, 2.0, 0, 3.0, 0.0, 0.0, 7), extra=curve + axes["system"])
    check("★LOAD_BODY_RZ — 좌표계 안의 회전 중심은 읽히지 않으므로 뺀다", not got[1] and got[2] == "dropped" and "원점" in got[3], got[:4])
    got = one("*LOAD_BODY_RX", f10(5, 2.0, 0, 3.0, 0.0, 0.0, 7), extra=curve + axes["system"])
    check("★LOAD_BODY_RX — 좌표계 안의 회전 중심은 어느 좌표인지 매뉴얼에 없어 뺀다", not got[4].of("*LOAD_BODY_RZ") and got[2] == "dropped" and "원점" in got[3], got[:4])
    skew = {"system": ["*DEFINE_COORDINATE_SYSTEM", f10(7, 100.0, 0.0, 20.0, 101.0, 1.0, 20.0), f10(99.0, 1.0, 20.0)], "vector": ["*DEFINE_COORDINATE_VECTOR", f10(7, 1.0, 1.0, 0.0, -1.0, 1.0, 0.0)]}
    r2 = round(.5 ** .5, 5)
    for ax, how, o, z in (("X", "system", [100.0, 0.0, 20.0], [r2, r2, 0.0]), ("Y", "system", [100.0, 0.0, 20.0], [-r2, r2, 0.0]), ("X", "vector", [0.0] * 3, [r2, r2, 0.0]), ("Z", "vector", [0.0] * 3, [0.0, 0.0, 1.0])):
        got = one("*LOAD_BODY_R" + ax, turn, extra=curve + skew[how])
        at = turned(got, 0) if got[4] and got[4].of("*LOAD_BODY_RZ") else None
        check("★LOAD_BODY_R%s — 좌표계(%s)의 축과 원점을 따른다" % (ax, how), got[2] == "exact" and at == (o, z, [0.0] * 3, [5.0, 2.0]), (got[:4], at))
    got = one("*LOAD_BODY_RY", turn, extra=curve + ["*DEFINE_COORDINATE_NODES", f10(7, 1, 2, 4, 1)])
    check("★LOAD_BODY_RY — 절점을 따라 도는 좌표계면 축을 정하지 못해 뺀다", not got[4].of("*LOAD_BODY_RZ") and got[2] == "dropped" and "FLAG 1" in got[3], got[:4])
    got = one("*LOAD_BODY_RX", f10(99, 2.0))
    check("★LOAD_BODY_RX — 없는 곡선이면 뺀다", not got[4].of("*LOAD_BODY_RZ") and got[2] == "dropped" and "곡선 99" in got[3], got[:4])
    got = one("*LOAD_BODY_RX", f10(5, 2.0, 5), extra=curve + ["*LOAD_BODY_RY", f10(5, 3.0), "*LOAD_BODY_RZ", f10(5, 4.0)])
    check("★셋을 함께 걸면 셋 다 옮기고, 읽히지 않는 LCIDDR 을 말한다", len(got[4].of("*LOAD_BODY_RZ")) == 3 and [turned(got, k)[1:] for k in (0, 2)] ==
          [([0.0, 1.0, 0.0], [0.0] * 3, [5.0, 3.0]), ([1.0, 0.0, 0.0], [0.0] * 3, [5.0, 2.0])] and turned(got, 1) == 0 and got[2] == "approx" and "LCIDDR 5" in got[3], got[:4])
    # LS-DYNA 의 힘은 각속도 벡터의 ω×(ω×r) 이고(Vol_I 33-28) 엔진은 카드마다 따로 더한다 — ω (100, 150, 200) · r (10, 5, 3) 에서 z 가속도가 손식 −252500 이 아니라 +97510 이었다(2026-12-26)
    for name, first, more, cls in (("두 축", "*LOAD_BODY_RX", ["*LOAD_BODY_RY", f10(5, 3.0)], "approx"), ("그대로 두는 _RZ 둘", "*LOAD_BODY_RZ", ["*LOAD_BODY_RZ", f10(5, 3.0)], "approx"),
                                   ("다른 하나를 뺀 것", "*LOAD_BODY_RX", ["*LOAD_BODY_RY", f10(99, 3.0)], "exact"), ("중력과 함께", "*LOAD_BODY_RX", ["*LOAD_BODY_Z", f10(5, 3.0)], "exact")):
        got = one(first, f10(5, 2.0), extra=curve + more)
        both = [run.cls(first), run.cls(more[0], int(more[0] == first))] if cls == "approx" else [run.cls(first)]
        check("%s회전 하중 — %s: 엔진이 따로 더하는 것을 %s" % ("★" if cls == "approx" else "", name, "말한다" if cls == "approx" else "말할 까닭이 없다"),
              both == [cls] * len(both) and ("따로 더한다" in run.why(first)) == (cls == "approx") and len(got[4].of("*LOAD_BODY_RZ")) == (1 if cls == "exact" else 2), (both, run.why(first)))
    got = one("*LOAD_BODY_RZ", f10(99, 2.0))
    check("★LOAD_BODY_RZ — 없는 곡선이면 뺀다(starter 오류 883)", not got[1] and got[2] == "dropped" and "곡선 99" in got[3], got[:4])
    got = one("*LOAD_BODY_RZ", f10(5, 2.0, 5), extra=curve)
    check("★LOAD_BODY_RZ — 읽히지 않는 LCIDDR 을 말한다", got[1] and got[2] == "approx" and "LCIDDR 5" in got[3], got[:4])
    got = one("*LOAD_BODY_RZ", row, extra=["*DEFINE_CURVE", f10(5), "%20g%20g" % (0, 1), "%20g%20g" % (0.5, 1)])
    check("★LOAD_BODY_RZ — 먼저 끝나는 곡선은 0 을 잇는다", got[1] and cells(got[1][0][0])[0] != "5" and "덮지 않는 시각" in got[3], got[:4])
    got = one("*LOAD_BODY_RZ", row, extra=curve + ["*LOAD_BODY_PARTS", f10(88)])
    check("★LOAD_BODY_RZ — 걸 파트를 잃으면 같이 뺀다", not got[1] and got[2] == "dropped" and "LOAD_BODY_PARTS" in got[3], got[:4])
    got = one("*BOUNDARY_PRESCRIBED_MOTION_RIGID_LOCAL", f10(2, 1, 2, 5, 1.0), extra=curve + ["*PART", "r", f10(2, 1, 2), "*MAT_RIGID", f10(2, "7.85E-09", 1000.0, 0.3), f10(0), f10(0), "*ELEMENT_SOLID", el(2, 2, *range(1, 9))])
    check("★강체의 국소 축으로 적은 강제 운동은 빼고 전역 축으로 읽힌다고 말한다", not got[1] and got[2] == "dropped" and "전역 축" in got[3], got[:4])

    # 스프링의 방향 — starter 는 전역 X 에 수직인 벡터 · (1, 0, 0) · 두 절점의 방향만 바르게 읽는다(엔진으로 재 봄)
    spring = ["*ELEMENT_DISCRETE", el(9, 9, 1, 7, 7), "*PART", "s", f10(9, 9, 9), "*SECTION_DISCRETE", f10(9, 0), f10(0.0), "*MAT_SPRING_ELASTIC", f10(9, 100.0)]
    for name, r, want in (("Y", f10(7, 0, 0.0, 2.0, 0.0), None), ("YZ", f10(7, 0, 0.0, 1.0, -1.0), None), ("(1, 0, 0)", f10(7, 0, 1.0, 0.0, 0.0), None), ("(2, 0, 0)", f10(7, 0, 2.0, 0.0, 0.0), [1.0, 0.0, 0.0]),
                          ("두 절점", f10(7, 2, 0.0, 0.0, 0.0, 2, 3), None)):
        got = one("*DEFINE_SD_ORIENTATION", r, extra=spring)
        c = cells(got[1][0][0]) if got[1] else []
        check("★스프링 방향 %s 은 남긴다" % name, got[2] == "exact" and run.cls("*ELEMENT_DISCRETE") != "dropped" and (got[1] == [[r]] if want is None else [float(x) for x in c[2:5]] == want), got[:4])
    for name, r, word in (("(1, 1, 0)", f10(7, 0, 1.0, 1.0, 0.0), "비스듬"), ("(-1, 0, 0)", f10(7, 0, -1.0, 0.0, 0.0), "비스듬"), ("IOP 1", f10(7, 1, 0.0, 1.0, 0.0), "IOP 1"), ("IOP 3", f10(7, 3, 0.0, 0.0, 0.0, 2, 3), "IOP 3"),
                          ("없는 절점", f10(7, 2, 0.0, 0.0, 0.0, 2, 77), "절점 77"), ("길이 0", f10(7, 0), "벡터가 0")):
        got = one("*DEFINE_SD_ORIENTATION", r, extra=spring)
        check("★스프링 방향 %s 은 빼고 까닭을 말한다" % name, not got[1] and got[2] == "dropped" and word in got[3] and run.cls("*ELEMENT_DISCRETE") == "dropped" and "스프링의 방향이 사라" in run.why("*ELEMENT_DISCRETE"), got[:4])
    far = ["*NODE", node(101, 0, -1, 0), node(102, 2, -1, 0), node(103, -1, 0, 0), node(104, -1, 2, 0)]
    for pair, keep in (((101, 102), False), ((103, 104), False), ((101, 104), True), ((102, 101), True)):
        got = one("*DEFINE_SD_ORIENTATION", f10(7, 2, 0.0, 0.0, 0.0, *pair), extra=spring + far)
        check("★두 절점의 방향 %d → %d — 첫 절점이 starter 의 빈자리((0, -1, 0) · (-1, 0, 0))에 있을 때만 뺀다" % pair, bool(got[1]) == keep and got[2] == ("exact" if keep else "dropped") and (keep or "첫 절점" in got[3]), got[:4])
    got = one("*DEFINE_SD_ORIENTATION", f10(7, 0, 0.0, 1.0, 0.0), f10(8, 1, 0.0, 1.0, 0.0), extra=spring)
    check("★스프링 방향 여럿 — 읽히지 않는 줄만 뺀다", got[1] == [[f10(7, 0, 0.0, 1.0, 0.0)]] and got[2] == "dropped" and run.cls("*ELEMENT_DISCRETE") != "dropped", got[:4])

    # 강체 벽 · 절점 강체
    wall = [f10(0), f10(0.0, 0.0, -1.0, 0.0, 0.0, 1.0), f10(1.0, 0.0, 0.0, 1.0, 1.0), f10(1.0, 2.0)]
    got = one("*RIGIDWALL_PLANAR_FINITE_MOVING", *wall)
    check("★움직이는 유한 벽은 그대로 둔다", got[1:3] == ([wall], "exact"), got[:4])
    got = one("*RIGIDWALL_PLANAR_FINITE_MOVING_ID", f10(4), *wall)
    check("★움직이는 유한 벽(_ID)", got[1:3] == ([[f10(4)] + wall], "exact"), got[:4])
    got = one("*RIGIDWALL_PLANAR_FINITE_MOVING_FORCES", *wall, f10(0))
    check("★움직이는 유한 벽(_FORCES)은 힘 출력이 빠진다고 말한다", got[1] == [wall + [f10(0)]] and got[2] == "approx" and "FORCES" in got[3], got[:4])
    body = [f10(50, 0, 3), f10(1.0, 7, 7), f10(1.0, 1.0, 1.0, 2.0), f10(1.0, 0.0, 0.0, 1.0, 0.0, 1.0), f10(0.0)]
    got = one("*CONSTRAINED_NODAL_RIGID_BODY_SPC_INERTIA", *body, extra=held)
    check("★구속과 관성을 함께 적은 절점 강체는 그대로 둔다", got[1:3] == ([body], "exact"), got[:4])

    # 점용접 — NSID · SN · SS 만 읽힌다
    weld = [f10(3), f10(0.0, 0.0, 10.0, 20.0, 2.0, 2.0)]
    got = one("*CONSTRAINED_GENERALIZED_WELD_SPOT", *weld, f10(4), weld[1], extra=held + ["*SET_NODE_LIST", f10(4), f10(5, 6, 7, 8)])
    check("★점용접(강체로 묶고 힘으로 끊는다)은 그대로 둔다", got[1:3] == ([weld + [f10(4), weld[1]]], "exact"), got[:4])
    got = one("*CONSTRAINED_GENERALIZED_WELD_SPOT", *weld, *weld, extra=held)
    check("★같은 절점을 두 용접이 쥐면 뒤의 것이 걸리지 않는다고 말한다", got[1:3] == ([weld + weld], "dropped") and "다른 점용접" in got[3] and "걸지 않는다" in got[3], got[:4])
    got = one("*CONSTRAINED_GENERALIZED_WELD_SPOT", f10(3, 0, 1, 0.1, 2, 1), f10(0.5, 0.2, 10.0, 20.0, 1.0, 3.0), extra=held)
    check("★점용접 — 읽히지 않는 칸을 말한다", got[1] and got[2] == "approx" and all(w in got[3] for w in ("FILTER 1", "WINDOW 0.1", "NPR 2", "TFAIL 0.5", "EPSF 0.2", "N 1", "M 3")) and "SN" not in got[3], got[:4])
    got = one("*CONSTRAINED_GENERALIZED_WELD_SPOT_ID", f10(1), *weld, f10(2), f10(77), weld[1], extra=held)
    check("★점용접(_ID) — 없는 세트의 벌만 ID 줄째 뺀다", got[1] == [[f10(1)] + weld] and got[2] == "dropped" and "세트 77" in got[3], got[:4])

    # 요소를 지우는 시각
    got = one("*DEFINE_ELEMENT_DEATH_SOLID", f10(1, 0.5), base=BASE)
    check("★요소를 지우는 시각은 그대로 둔다", got[1:3] == ([[f10(1, 0.5)]], "exact"), got[:4])
    got = one("*DEFINE_ELEMENT_DEATH_SOLID_SET", f10(9, 0.5), extra=["*SET_SOLID", f10(9), f10(1)])
    check("★세트로 적은 것도", got[1:3] == ([[f10(9, 0.5)]], "exact"), got[:4])
    got = one("*DEFINE_ELEMENT_DEATH_SOLID_SET", f10(9, 0.5))
    check("★없는 세트는 뺀다(starter 오류 471)", not got[1] and got[2] == "dropped" and "세트 9" in got[3], got[:4])
    got = one("*DEFINE_ELEMENT_DEATH_SOLID", f10(1, 0.5, 4, 1, 2, 0, 50.0))
    check("★상자 · 묶음으로 지우는 규칙은 읽히지 않는다고 말한다", got[1] and got[2] == "approx" and all(w in got[3] for w in ("BOXID", "IDGRP", "PERCENT")), got[:4])
    got = one("*DEFINE_ELEMENT_DEATH_SOLID", f10(1, 0.0), f10(1, 0.5))
    check("★시각이 0 인 줄은 빼고 말한다(starter 는 지우지 않는다)", got[1] == [[f10(1, 0.5)]] and got[2] == "dropped" and "TIME" in got[3], got[:4])
    rc, o, _ = run(BASE + ["*SET_SOLID", f10(9), f10(1), "*Define_Element_Death_Solid_Set_Title", "erase", f10(9, 0.5)])
    check("★제목이 붙은 이름은 말없이 버려지므로 제목을 뗀다(소문자로 적었어도)", o is not None and o.of("*DEFINE_ELEMENT_DEATH_SOLID_SET") == [[f10(9, 0.5)]], run.log[-300:])
    for name, cards, kw, want in (("BIRTH_DEATH", ["*boundary_spc_set_birth_death", f10(3, 0, 1, 1, 1), f10(0.0, 0.0)], "*BOUNDARY_SPC_SET", [f10(3, 0, 1, 1, 1)]), ("ID", ["*boundary_spc_set_id", f10(1), f10(3, 0, 1), f10(3, 0, 0, 1)], "*BOUNDARY_SPC_SET", [f10(3, 0, 1), f10(3, 0, 0, 1)])):
        rc, o, _ = run(BASE + held + cards)
        check("★이름의 옵션(%s)을 떼는 자리 — 소문자로 적은 덱에서 멈추지 않는다" % name, o is not None and o.of(kw) == [want], run.log[-300:])
    got = one("*DEFINE_ELEMENT_DEATH_BEAM", f10(1, 0.5))
    check("보를 지우는 카드는 뺀다(starter 가 솔리드로 읽는다)", not got[1] and got[2] == "dropped", got[:4])

    # 절점을 옮기는 변환
    shift = lambda *ops: ["*DEFINE_TRANSFORMATION", f10(4)] + list(ops)
    for name, ops in (("TRANSL", ["TRANSL    " + f10(1.0, 2.0, 3.0)]), ("ROTATE · SCALE", ["ROTATE    " + f10(0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 90.0), "SCALE     " + f10(2.0, 2.0, 2.0)]), ("ROTATE3NA(N3 = N1)", ["ROTATE3NA " + f10(1, 2, 1, 90.0)])):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        check("★절점 변환 %s — 정의와 함께 남긴다" % name, o.of("*NODE_TRANSFORM") == [[f10(4, 3)]] and o.of("*DEFINE_TRANSFORMATION") == [[f10(4)] + ops] and run.cls("*NODE_TRANSFORM") == run.cls("*DEFINE_TRANSFORMATION") == "exact",
              (rc, run.why("*NODE_TRANSFORM"), run.why("*DEFINE_TRANSFORMATION")))
    for name, ops, word in (("MATRIX", ["MATRIX", f10(1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0), f10(0.0, 0.0, 1.0, 0.0, 1.0, 0.0, 0.0, 1.0)], "MATRIX"), ("ROTATE3NA(N3 ≠ N1)", ["ROTATE3NA " + f10(1, 2, 3, 90.0)], "ROTATE3NA"), ("TRANSL2ND(A3 = 0)", ["TRANSL2ND " + f10(1, 2)], "TRANSL2ND")):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        check("★절점 변환 %s — starter 가 틀리게 읽으므로 둘 다 빼고 말한다" % name, rc == 3 and not o.of("*NODE_TRANSFORM") and not o.of("*DEFINE_TRANSFORMATION") and word in run.why("*DEFINE_TRANSFORMATION") and "변환 4" in run.why("*NODE_TRANSFORM"),
              (rc, run.why("*NODE_TRANSFORM"), run.why("*DEFINE_TRANSFORMATION")))
    # POINT 의 자리는 앞의 변환을 모두 따라간다(Vol_I 154478) — 축을 셈해 바로 적는다. 뒤의 수는 손으로 셈한 (방향의 반 · 지나는 점 · 각)이다
    P = lambda i, *x: "     POINT" + f10(i, *x)
    T = lambda op, *x: "%10s" % op + f10(*x)
    AXIS = [P(1, 0.0, 0.0, 0.0), P(2, 0.0, 0.0, 1.0)]
    for name, ops, want in (("앞에 TRANSL", [T("TRANSL", 5.0)] + AXIS + [T("ROTATE", 1, 2, 90.0)], [(0, 0, .5, 5, 0, 0, 90)]),
                            ("POINT 뒤에 TRANSL", AXIS + [T("TRANSL", 5.0), T("ROTATE", 1, 2, 90.0)], [(0, 0, .5, 5, 0, 0, 90)]),
                            ("앞에 SCALE(빈 칸은 1)", [P(1, 1.0, 1.0, 0.0), P(2, 1.0, 1.0, 1.0), T("SCALE", 2.0, 0.0, 3.0), T("ROTATE", 1, 2, 90.0)], [(0, 0, .5, 2, 1, 0, 90)]),
                            ("앞에 ROTATE", [P(1, 1.0, 0.0, 0.0), P(2, 1.0, 1.0, 0.0), T("ROTATE", 0.0, 0.0, 1.0, 1.0, 1.0, 0.0, 90.0), T("ROTATE", 1, 2, 30.0)], [(0, 0, .5, 1, 1, 0, 90), (-.5, 0, 0, 2, 1, 0, 30)]),
                            ("앞에 TRANSL 과 SCALE", [P(1, 3.0, 0.0, 0.0), P(2, 4.0, 0.0, 0.0), T("TRANSL", 1.0), T("SCALE", 2.0), T("ROTATE", 1, 2, 30.0)], [(.5, 0, 0, 8, 0, 0, 30)]),
                            ("앞에 MIRROR", [P(1, 3.0, 0.0, 0.0), P(2, 4.0, 0.0, 0.0), T("MIRROR", 2.0, 1.0, 0.0, 3.0, 1.0), T("ROTATE", 1, 2, 30.0)], [(-.5, 0, 0, 1, 0, 0, 30)]),
                            ("축을 바로 적은 ROTATE 도(앞 두 칸을 POINT 번호로 읽는다)", AXIS + [T("ROTATE", 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 30.0), T("ROTATE", 1, 2, 40.0)], [(.5, 0, 0, 0, 0, 0, 30), (0, -.25, .4330127, 0, 0, 0, 40)])):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        got = [tuple(float(r[k:k + 10]) for k in range(10, 80, 10)) for r in (o.of("*DEFINE_TRANSFORMATION") or [[]])[0] if r.startswith("ROTATE")]
        check("★POINT 로 적은 축 — %s" % name, len(got) == len(want) and all(abs(x - y) < 1e-6 for a, b in zip(got, want) for x, y in zip(a, b)) and "축을 바로" in run.why("*DEFINE_TRANSFORMATION"), (rc, got, run.why("*DEFINE_TRANSFORMATION")))
    STILL = T("ROTATE", 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0)
    for name, ops, want in (("축을 바로 적은 것", [T("TRANSL", 5.0), STILL], [T("TRANSL", 5.0), STILL]), ("빈 줄 같은 것", [T("TRANSL", 5.0), T("ROTATE")], [T("TRANSL", 5.0), T("ROTATE")]),
                            ("축이 X 인 것(첫 칸 1 은 번호로도 읽힌다)", [T("TRANSL", 5.0), T("ROTATE", 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)], [T("TRANSL", 5.0), T("ROTATE", 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)])):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        check("★각이 0 인 ROTATE 는 제자리다 — %s 때문에 다른 변환까지 빼지 않는다" % name, o.of("*DEFINE_TRANSFORMATION") == [[f10(4)] + want] and len(o.of("*NODE_TRANSFORM")) == 1 and run.cls("*DEFINE_TRANSFORMATION") == "exact", (rc, o.of("*DEFINE_TRANSFORMATION"), run.why("*DEFINE_TRANSFORMATION")))
    rc, o, _ = run(BASE + held + shift(*AXIS, STILL, T("ROTATE", 1, 2, 40.0)) + ["*NODE_TRANSFORM", f10(4, 3)])
    b = (o.of("*DEFINE_TRANSFORMATION") or [[]])[0]
    check("★POINT 가 있는 덱에서는 그 줄을 0 만큼 옮기는 TRANSL 로 적는다(앞 두 칸을 번호로 읽는다)", len(b) == 5 and cells(b[3])[0] == "TRANSL" and all(float(x) == 0 for x in cells(b[3])[1:4]) and cells(b[4])[0] == "ROTATE" and float(cells(b[4])[7]) == 40, (b, run.why("*DEFINE_TRANSFORMATION")))
    rc, o, _ = run(BASE + held + shift(*AXIS, T("ROTATE", 1, 9, 0.0)) + ["*NODE_TRANSFORM", f10(4, 3)])
    check("없는 POINT 를 가리켜도 각이 0 이면 제자리다", len(o.of("*NODE_TRANSFORM")) == 1 and "POINT 9" not in run.why("*DEFINE_TRANSFORMATION"), run.why("*DEFINE_TRANSFORMATION"))
    rc, o, _ = run(BASE + held + shift(T("transl", 5.0), *[l.replace("POINT", "point") for l in AXIS], T("Rotate", 1, 2, 90.0)) + ["*NODE_TRANSFORM", f10(4, 3)])
    b = (o.of("*DEFINE_TRANSFORMATION") or [[]])[0]
    check("★소문자로 적은 변환 이름은 대문자로 적는다", [cells(l)[0] for l in b[1:]] == ["TRANSL", "POINT", "POINT", "ROTATE"] and [float(x) for x in cells(b[4])[1:]] == [0, 0, .5, 5, 0, 0, 90] and float(cells(b[1])[1]) == 5, (b, run.why("*DEFINE_TRANSFORMATION")))
    SIX = [P(i, *x) for i, x in enumerate(((0, 0, 0), (1, 0, 0), (0, 1, 0), (5, 5, 5), (5, 6, 5), (5, 5, 6)), 1)]
    for name, ops, word in (("앞의 변환을 절점으로 정했다", AXIS + [T("TRANSL2ND", 1, 2, 2.0), T("ROTATE", 1, 2, 90.0)], "TRANSL2ND"), ("변환 뒤의 POS6P", SIX + [T("TRANSL", 1.0), T("POS6P", 1, 2, 3, 4, 5, 6)], "POS6P"),
                            ("없는 POINT", AXIS + [T("ROTATE", 1, 9, 90.0)], "POINT 9"), ("뒤에 적은 POINT", [T("ROTATE", 1, 2, 90.0)] + AXIS, "POINT 1"), ("두 POINT 가 한 자리", [P(1), P(2), T("ROTATE", 1, 2, 90.0)], "방향이 0")):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        check("★POINT 로 적은 축을 셈하지 못하면 빼고 말한다 — %s" % name, not o.of("*NODE_TRANSFORM") and not o.of("*DEFINE_TRANSFORMATION") and word in run.why("*DEFINE_TRANSFORMATION"), (rc, run.why("*DEFINE_TRANSFORMATION")))
    for name, ops in (("POS6P 혼자", SIX + [T("POS6P", 1, 2, 3, 4, 5, 6)]), ("돌리지 않으면 POINT 를 손대지 않는다", AXIS + [T("TRANSL", 1.0)])):
        rc, o, _ = run(BASE + held + shift(*ops) + ["*NODE_TRANSFORM", f10(4, 3)])
        check("★절점 변환 %s — 그대로" % name, o.of("*DEFINE_TRANSFORMATION") == [[f10(4)] + ops] and run.cls("*DEFINE_TRANSFORMATION") == "exact", (rc, run.why("*DEFINE_TRANSFORMATION")))
    for name, r, word in (("변환", f10(6, 3), "변환 6"), ("세트", f10(4, 77), "세트 77")):
        rc, o, _ = run(BASE + held + shift("TRANSL    " + f10(1.0)) + ["*NODE_TRANSFORM", r])
        check("★절점 변환 — 없는 %s 을 가리키면 뺀다" % name, not o.of("*NODE_TRANSFORM") and word in run.why("*NODE_TRANSFORM"), run.why("*NODE_TRANSFORM"))
    rc, o, _ = run(BASE + held + shift("TRANSL    " + f10(9.0)) + ["*NODE_TRANSFORM", f10(4, 3), "*DEFINE_BOX", f10(2, -1.0, 2.0, -1.0, 2.0, -1.0, 2.0), "*RIGIDWALL_PLANAR", f10(0, 0, 2), f10(0.0, 0.0, -1.0, 0.0, 0.0, 1.0)])
    check("★절점을 옮기면 상자 안의 절점을 정하지 않는다(옮기기 앞의 좌표다)", not o.of("*RIGIDWALL_PLANAR") and "*NODE_TRANSFORM" in run.why("*RIGIDWALL_PLANAR"), run.why("*RIGIDWALL_PLANAR"))


def beam_cards(run):
    print("V 보의 옵션 카드 — 요소는 남기고, 읽히지 않는 것은 뜻을 가진 칸만 말한다")
    E = "*ELEMENT_BEAM"
    bar = BASE + ["*PART", "bar", f10(3, 3, 1), "*SECTION_BEAM", f10(3, 1, 1.0, 2, 0), f10(1.0, 1.0, 1.0, 1.0)]
    def one(kw, *rows, head="*KEYWORD"):
        rc, o, _ = run(bar + [kw] + list(rows), head=head)
        return o.of(kw) if o else None, run.cls(kw), run.why(kw)
    # Card 1 의 빈 칸 — 뒤 칸이 앞으로 당겨지면 LOCAL 이 끝 풀림이 된다
    a, b = el(9, 3, 1, 2, 3), el(10, 3, 5, 6, 7)
    local = a + " " * 32 + "%8d" % 2
    got = one(E, local, b)
    check("★풀림 칸이 비고 LOCAL 만 적은 보 — 글자 그대로 둔다", got[:2] == ([[local, b]], "exact"), got)
    for name, r, n in (("RR2 만", a + " " * 24 + "%8d" % 1, 1), ("방향 절점이 비고 RT1 만", el(9, 3, 1, 2) + " " * 8 + "%8d" % 7, 1), ("방향 절점과 풀림이 비고 LOCAL 만", el(9, 3, 1, 2) + " " * 40 + "%8d" % 1, 0)):
        got = one(E, r, b)
        check("★%s 적은 보 — 글자 그대로 두고 풀림은 제 칸으로 센다" % name, got[0] == [[r, b]] and got[1] == ("dropped" if n else "exact") and ("보 1 개의 끝 풀림" in got[2]) == bool(n), got)

    # 옵션 카드 — ORIENTATION 만 읽힌다(잼 2026-12-23: 나머지는 옵션 없는 보와 안쪽 값이 같다)
    o1, o2 = el(9, 3, 1, 2), el(10, 3, 5, 6)
    R16 = lambda *v: "".join("%16s" % x for x in v)
    opt = {"THICKNESS": (R16(2.0, 2.0, 3.0, 3.0), R16(0.0, 0.0), "단면 치수"), "SECTION": ("SECTION_11" + f10(2.0, 2.0), " " * 10 + f10(0.0), "단면 치수"), "PID": (f10(1, 1), f10(0, 0), "용접이 잇는 파트"),
           "OFFSET": (f10(0.0, 0.5, 0.0, 0.0, 0.5), f10(0.0, 0.0), "축의 옮김"), "ORIENTATION": (f10(0.0, 1.0, 0.0), f10(0.0, 0.0, 1.0), None)}
    names = [(k,) for k in opt] + [("THICKNESS", "PID"), ("THICKNESS", "OFFSET"), ("THICKNESS", "ORIENTATION"), ("SECTION", "PID"), ("SECTION", "OFFSET"), ("SECTION", "ORIENTATION"), ("PID", "OFFSET"), ("PID", "ORIENTATION"),
                                   ("THICKNESS", "PID", "OFFSET"), ("SECTION", "PID", "OFFSET")]
    for ks in names:
        kw, way = E + "_" + "_".join(ks), "ORIENTATION" in ks
        c1, c2 = (o1, o2) if way else (a, b)
        rows = [c1] + [opt[k][0] for k in ks] + [c2] + [opt[k][1] for k in ks]
        said = [opt[k][2] for k in ks if opt[k][2]]
        got = one(kw, *rows)
        check("★%s — 요소와 옵션 카드를 그대로 두고 읽히지 않는 값을 말한다" % kw[13:], got[0] == [rows] and got[1] == ("approx" if said else "exact") and all(("보 1 개" in got[2], w in got[2]) == (True, True) for w in said) and "ORIENTATION" not in got[2], got)
    rows = [a, R16(0.0, 0.0), f10(0.0), b, "", ""]
    got = one(E + "_THICKNESS_OFFSET", *rows)
    check("★옵션 카드의 값이 모두 0 이거나 비었으면 옮긴 것이다", got[1] == "exact", got)
    raw = open(os.path.join(run.root, "c%03d" % run.n, "x.k"), encoding="utf-8").read()
    check("쉼표로 적은 0 도 값이 아니다", one(E + "_THICKNESS", a, "0.0,0.0,0.0,0.0")[1] == "exact" and one(E + "_THICKNESS", a, "2.0,2.0")[1] == "approx", run.why(E + "_THICKNESS"))
    check("★마지막 보의 옵션 카드는 비었어도 줄을 남긴다(없으면 starter 오류 100102)", "\n".join(rows) + "\n*" in raw, raw[-300:])
    rc, o, _ = run(BASE + ["*PART", "skin", f10(4, 4, 1), "*SECTION_SHELL", f10(4, 2), f10(1.0, 1.0, 1.0, 1.0), "*ELEMENT_SHELL_THICKNESS", el(9, 4, 1, 2, 3, 4), "", "", "", "*SET_NODE_LIST", f10(3), f10(1, 2)])
    check("★셸의 두께 카드도 — 그 뒤의 빈 줄은 뗀다", el(9, 4, 1, 2, 3, 4) + "\n\n*" in o.raw, o.raw[-300:])
    bar[-1] = f10(0.0, 0.0)
    got = one(E + "_THICKNESS", a, opt["THICKNESS"][0])
    check("★섹션의 단면 치수가 0 이면 starter 가 멈춘다고 말한다", run.cls("*SECTION_BEAM") == "dropped" and "오류 2092" in run.why("*SECTION_BEAM"), run.why("*SECTION_BEAM"))
    bar[-1] = f10(1.0, 1.0, 1.0, 1.0)
    got = one(E + "_THICKNESS", a + "%8d" % 1, opt["THICKNESS"][0], b, opt["THICKNESS"][0])
    check("★옵션이 붙은 보의 끝 풀림도 말한다 — 옵션 카드의 수를 풀림으로 세지 않는다", "보 1 개의 끝 풀림" in got[2] and "보 2 개" in got[2] and got[1] == "dropped", got)
    got = one(E + "_ORIENTATION", el(9, 0, 1, 2), f10(0.0, 1.0, 0.0), o2, f10(0.0, 0.0, 1.0))
    check("★PID 가 0 인 보는 옵션 카드째 뺀다", got[0] == [[o2, f10(0.0, 0.0, 1.0)]] and got[1] == "dropped" and "PID" in got[2], got)
    L20 = lambda *v: "".join("%20s" % x for x in v)
    got = one(E + "_ORIENTATION+", L20(9, 3, 1, 2), L20(0.0, 1.0, 0.0), L20(10, 3, 5, 6), L20(0.0, 0.0, 1.0))
    rows = first(Out(os.path.join(run.root, "c%03d" % run.n, "x.k")), E + "_ORIENTATION")
    check("★20 칸 꼴(+) — 방향 벡터를 카드의 열 칸으로 옮긴다", rows and rows[0] == o1 and [float(x) for x in cells(rows[1])[:3]] == [0.0, 1.0, 0.0] and [float(x) for x in cells(rows[3])[:3]] == [0.0, 0.0, 1.0], rows)
    for kw, more in (("_WARPAGE", [f10(4, 5)]), ("_OFFSET_ORIENTATION", [f10(0.0), f10(0.0, 1.0)]), ("_SCALAR", [R16(1.0, 1.0)])):
        got = one(E + kw, a, *more)
        check("%s — starter 가 받지 않거나 뜻이 다른 보는 뺀다" % kw[1:], got[:2] == ([], "dropped"), got)


def reading(raw):
    """낸 덱을 LS-DYNA 처럼 읽는다 — 카드마다 (이름, 칸들). 칸 폭은 덱의 머리와 이름 끝의 표지가 정한다(Vol_I 19315)"""
    deck, out = 8, []
    for l in raw.split("\n"):
        if l.startswith("*KEYWORD"):
            deck = 20 if "LONG=Y" in l else 10 if "I10=Y" in l else 8
        elif l.startswith("*"):
            mark = l.strip()[-1]
            out.append((l.split()[0].upper().rstrip("+-%"), []))
            iw = {"+": 20, "%": 10, "-": 8}.get(mark, deck)
        elif l and l[0] != "$" and out:
            kw, rows = out[-1]
            rw, w = 20 if iw == 20 else 16, [max(iw, 10)] * 8
            if titled(kw, len(rows) + 1):
                rows.append([l.strip()])
                continue
            if kw.startswith("*ELEMENT_"):
                w = [iw, iw, rw, iw] if kw.startswith("*ELEMENT_SPH") else [iw] * 10
            elif kw == "*NODE":
                w = [iw, rw, rw, rw, iw, iw]
            elif kw.startswith(("*DEFINE_CURVE", "*DEFINE_TABLE")) and len(rows) >= 1 + kw.endswith("_TITLE"):
                w = [20] * 4
            f = [l[sum(w[:i]):sum(w[:i + 1])].strip() for i in range(len(w))]
            for i, t in enumerate(f):
                try:
                    f[i] = float("%.6g" % float(t)) if t else 0.0
                except ValueError:
                    pass
            while f and f[-1] == 0.0:
                f.pop()
            rows.append(f + ["넘침"] * (len(l.rstrip()) > sum(w)))
    return out


def marks(run):
    """이름 끝의 폭 표지(` +` · ` %` · ` -`) — 새로 짓거나 갈아 적는 카드도 자료 줄의 폭과 표지가 맞아야 한다(검토 F-3). 표지가 빠지면 오류 없이 다른 값으로 읽힌다."""
    print("V 폭 표지")
    shells = ["*PART", "skin", f10(5, 5, 1), "*SECTION_SHELL", f10(5, 2), f10(0.5, 0.5, 0.5, 0.5)]
    plate = shells + ["*ELEMENT_SHELL", el(51, 5, 1, 2, 3, 4), el(52, 5, 5, 6, 7, 8)]
    spare = ["*NODE"] + [node(700 + i, 50 + i, 0, 0) for i in range(4)]
    beam = ["*NODE", node(61, 9, 0, 0), node(62, 10, 0, 0), node(63, 9, 5, 0)]
    bird = ["*SECTION_SPH", f10(8, 1.2, 0.2, 2.0), "*PART", "bird", f10(8, 8, 1)]
    touch = lambda kw, *more: ["*CONTACT_" + kw, f10(1, 2, 3, 3), f10(0.1, 0.05), f10(1.0, 1.0)] + list(more)
    held = [node(i + 1, *c, *((7, 0) if i < 4 else (0, 0))) for i, c in enumerate(CUBE)]
    rigid3 = TWO + RIGID3
    M, V = "*MAT_GURSON", "*MAT_GENERAL_VISCOELASTIC"
    gurson = [f10(9, "7.85E-09", 2.1e5, 0.3, 250.0), f10(0.3, 0.1), f10(0.0), f10(0.0), f10(0.0), f10(0.0)]
    visco = [f10(9, "1.0E-09", 2000.0), f10(0), f10(10.0, 100.0), f10(1.0, 0.0)]
    soft = TWO[:-1] + [f10(2, 1, 9)]
    early = ["*DEFINE_CURVE", f10(7), "%20g%20g" % (0, 1), "%20g%20g" % (0.5, 1)]
    q8 = ["*NODE"] + [node(80 + i, *c) for i, c in enumerate([(0.5, 0, 0), (1, 0.5, 0), (0.5, 1, 0), (0, 0.5, 0)])]
    cases = {                                          # 이름 → (표준 폭의 바탕, 표지를 붙여 볼 카드)
        "관성의 축 → *DEFINE_COORDINATE_VECTOR": (TWO + RIGID3[:RIGID3.index("*PART")] + RIGID3[RIGID3.index("*PART") + 3:], ["*PART_INERTIA", "r", f10(3, 1, 3), f10(1.0, 2.0, 3.0, 0.7, 1, 0), f10(10.0, 1.0, 0.0, 12.0, 0.0, 14.0), f10(0.0), f10(1.0, 1.0, 0.0, 0.0, 1.0, 0.0, 0)]),
        "입자의 NEND": (TWO + spare + bird, ["*ELEMENT_SPH", el(700, 8) + "%16s" % "2.0E-06" + el(702)]),
        "부피로 적은 입자의 NEND": (TWO + spare + bird, ["*ELEMENT_SPH_VOLUME", el(700, 8) + "%16s" % "2.0" + el(702)]),
        "값 하나인 *DEFINE_TABLE_2D": (TWO + CV, ["*DEFINE_TABLE_2D", f10(30), "%20s%20s" % ("2.5", "3")]),
        "값 하나인 *DEFINE_TABLE": (TWO, ["*DEFINE_TABLE_TITLE", "rates", f10(30), "%20s" % "2.5"] + CV),
        "세트 — *SET_SEGMENT_COLLECT": (TWO, ["*SET_SEGMENT_COLLECT", f10(4), f10(5, 6, 7, 8), "*SET_SEGMENT_COLLECT", f10(4), f10(1, 2, 3, 4)]),
        "세트 — *SET_PART_ADD": (TWO, ["*SET_PART_LIST", f10(6), f10(1), "*SET_PART_ADD_TITLE", "both", f10(7), f10(6)]),
        "세트 — *SET_SOLID_LIST": (TWO, ["*SET_SOLID_LIST", f10(6), f10(1, 2)]),
        "강체 절점의 구속": (rigid3, ["*BOUNDARY_SPC_NODE", f10(301, 0, 1, 1), "*SET_NODE_LIST", f10(4), f10(302, 1, 2), "*BOUNDARY_SPC_SET", f10(4, 0, 1, 0, 1)]),
        "강체 절점의 강제 운동": (rigid3 + CV, ["*SET_NODE_LIST", f10(4), f10(301, 302, 1), "*BOUNDARY_PRESCRIBED_MOTION_SET", f10(4, 3, 0, 3, 2.0, 0, "1.0E+28", 0.0)]),
        "받지 않는 재질": (soft, [M + "_TITLE", "porous"] + gurson),
        "일반 점탄성 재질": (soft, [V + "_TITLE", "gel"] + visco),
        "받지 않는 솔리드 섹션": (TWO[:-1] + [f10(2, 6, 1)], ["*SECTION_SOLID_EFG", f10(6, 41), f10(1.1, 1.1, 1.1)]),
        "셸 세트의 압력": (TWO + CV + plate, ["*SET_SHELL_LIST", f10(4), f10(51, 52), "*LOAD_SHELL_SET", f10(4, 3, 2.0)]),
        "셸 요소의 압력": (TWO + CV + plate, ["*LOAD_SHELL_ELEMENT", f10(51, 3, 2.0)]),
        "이름을 바꾼 접촉": (TWO, touch("SURFACE_TO_SURFACE")),
        "열전달 접촉": (TWO, touch("AUTOMATIC_SURFACE_TO_SURFACE_THERMAL", f10(1.0))),
        "깨지는 접착": (TWO, touch("AUTOMATIC_SURFACE_TO_SURFACE_TIEBREAK", f10(2, 10.0, 10.0))),
        "읽지 않는 접촉 칸": (TWO, ["*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE", f10(1, 2, 3, 3), f10(0.1, 0.05, 1.0, 0.0, 20.0), f10(1.0, 1.0)]),
        "깨지는 묶음": (TWO, ["*SET_NODE_LIST", f10(4), f10(1, 101), "*CONSTRAINED_TIED_NODES_FAILURE", f10(4, 0.1, 1)]),
        "2차 셸": (TWO + shells + q8, ["*ELEMENT_SHELL", el(51, 5, 1, 2, 3, 4, 80, 81, 82, 83)]),
        "마찰표의 기본값": (TWO, touch("AUTOMATIC_SURFACE_TO_SURFACE")[:2] + [f10(-2.0, 3), f10(1.0, 1.0)] + touch("AUTOMATIC_SINGLE_SURFACE")[:2] + [f10(-2.0, 3), f10(1.0, 1.0)] + ["*DEFINE_FRICTION", f10(3, 0.1, 0.05, 1.0), f10(1, 2, 0.3, 0.2)]),
        "숫자 이름의 재질": (soft, ["*MAT_003", f10(9, "7.85E-09", 2.1e5, 0.3, 250.0), f10(0.0)]),
        "구속의 켜고 끄는 시각": (TWO, ["*BOUNDARY_SPC_NODE_BIRTH_DEATH", f10(1, 0, 1, 1), f10(0.0, "1.0E+20")]),
        "해석보다 먼저 끝나는 곡선": (TWO, early + ["*LOAD_NODE_POINT", f10(1, 3, 7, 2.0)]),
        "상수 열팽창": (TWO, ["*MAT_ADD_THERMAL_EXPANSION", f10(1, 0, "1.0E-05")]),
        "상자로 고른 초기 속도": (TWO, ["*DEFINE_BOX", f10(7, -1.0, 9.0, -1.0, 9.0, 0.9, 1.1), "*INITIAL_VELOCITY", f10(0, 0, 7), f10(0.0, 0.0, -100.0)]),
        "국소 좌표계의 초기 속도": (TWO, ["*DEFINE_COORDINATE_SYSTEM", f10(20, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0), f10(0.0, 1.0, 0.0), "*INITIAL_VELOCITY_NODE", f10(5, 10.0, 20.0, 30.0, 0.0, 0.0, 0.0, 20)]),
        "바탕 좌표계": (TWO, ["*DEFINE_COORDINATE_SYSTEM", f10(10, 1.0, 0.0, 0.0, 2.0, 0.0, 0.0), f10(1.0, 1.0, 0.0), "*DEFINE_COORDINATE_SYSTEM", f10(20, 1.0, 0.0, 0.0, 1.0, 1.0, 0.0, 10), f10(0.0, 1.0, 0.0)]),
        "절점 카드의 구속 칸": (BASE[9:], ["*NODE"] + held),
        "적층의 탄성 층": (TWO + ["*NODE"] + [node(71 + i, 30 + c[0], c[1], 0) for i, c in enumerate(CUBE[:4])] + ["*ELEMENT_SHELL", el(51, 5, 71, 72, 73, 74)], ["*PART_COMPOSITE", "ply", f10(5, 2, 0.8333), f10(1, 0.5, 0.0, 0, 1, 0.7, 30.0, 0)]),
        "보의 단면": (TWO + beam + ["*PART", "bar", f10(6, 6, 1), "*ELEMENT_BEAM", el(61, 6, 61, 62, 63)], ["*SECTION_BEAM", f10(6, 1, 1.0, 2, 0), f10(3.0, 3.0, 1.0, 1.0)]),
        "파손값의 제외 번호": (TWO, ["*MAT_ADD_EROSION", f10(1, 1234.0, 1234.0, 0.5), f10(-50.0, 1234.0)]),
    }
    signed = lambda cards, m: [l + m if l[0] == "*" else l for l in cards]
    for name, (base, cards) in cases.items():
        rc, o, _ = run(base + cards)
        want, says = o and reading(o.raw), [(c["keyword"], c["class"]) for c in run.rep["cards"]] if o else []
        check("%s — 표준 폭" % name, o is not None and not any("넘침" in r for _, rows in want for r in rows), run.log[-300:])
        for how, head, lines in (("` +`", "*KEYWORD", base + signed(longer(cards), " +")), ("` %`", "*KEYWORD", base + signed(tenth(cards), " %")), ("LONG 덱의 ` -`", "*KEYWORD LONG=Y", longer(base) + signed(cards, " -")),
                                 ("LONG 덱의 ` %`", "*KEYWORD LONG=Y", longer(base) + signed(tenth(cards), " %")), ("LONG=Y", "*KEYWORD LONG=Y", longer(base + cards))):
            rc, o, _ = run(lines, head=head)
            got = o and reading(o.raw)
            check("★%s — %s 도 같은 값이다" % (name, how), got == want and [(c["keyword"], c["class"]) for c in run.rep["cards"]] == says, [x for x in zip(got or [], want or []) if x[0] != x[1]][:3] or (len(got or []), run.log[-200:]))


def stacked(run):
    """한 키워드 아래 겹쳐 적은 섹션(Vol_I 「For each … section add one set of cards」) — 갈라 적은 덱과 같은 카드 · 같은 보고여야 한다(검토 F-8)."""
    print("V 겹쳐 적은 섹션")
    more = [node(i + 201, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)]
    beams = ["*ELEMENT_BEAM", el(21, 5, 1, 2, 3), el(22, 6, 5, 6, 7)]
    lamp = ["*SECTION_SPH", f10(8, 1.2, 0.2, 2.0)]
    steel = ["*MAT_ELASTIC", f10(9, 7.85e-9, 2.1e5, 0.3)]
    weld = ["*MAT_SPOTWELD", f10(9, 7.85e-9, 2.1e5, 0.3, 300.0)]
    cases = {
        "*SECTION_BEAM 1(네모)": ("*SECTION_BEAM", [f10(5, 1, 1.0, 2, 0), f10(1.0, 1.0, 3.0, 3.0)], [f10(6, 1, 1.0, 2, 0), f10(2.0, 2.0, 3.0, 3.0)], beams + steel),
        "*SECTION_BEAM 9(점용접)": ("*SECTION_BEAM", [f10(5, 9, 1.0, 2, 1), f10(0.3)], [f10(6, 9, 1.0, 2, 1), f10(0.2)], beams + weld),
        "*SECTION_BEAM 2 · 단면 이름": ("*SECTION_BEAM", [f10(5, 2, 1.0, 2, 0), "SECTION_11" + f10(2.0, 3.0), "OPTCARD"], [f10(6, 1, 1.0, 2, 0), f10(1.0, 1.0, 3.0, 3.0)], beams + steel),
        "*SECTION_BEAM 12(세 줄)": ("*SECTION_BEAM", [f10(5, 12, 1.0), f10(1.0, 0.1, 0.1, 0.2), f10(0.0, 0.0)], [f10(6, 1, 1.0, 2, 0), f10(1.0, 1.0, 3.0, 3.0)], beams + steel),
        "*SECTION_BEAM 12 · 단면 이름": ("*SECTION_BEAM", [f10(5, 12, 1.0), "SECTION_11" + f10(2.0, 3.0)], [f10(6, 1, 1.0, 2, 0), f10(1.0, 1.0, 3.0, 3.0)], beams + steel),
        "*SECTION_DISCRETE": ("*SECTION_DISCRETE", [f10(5, 0), f10(0.0)], [f10(6, 0), f10(0.0)], ["*ELEMENT_DISCRETE", el(21, 5, 1, 2), el(22, 6, 5, 6), "*MAT_SPRING_ELASTIC", f10(9, 100.0)]),
        "*SECTION_SEATBELT": ("*SECTION_SEATBELT", [f10(5)], [f10(6)], CV + ["*ELEMENT_SEATBELT", el(21, 5, 1, 2), el(22, 6, 5, 6), "*MAT_SEATBELT", f10(9, "1.0E-06", 3, 3, 0.1)]),
        "*SECTION_SPH": ("*SECTION_SPH", [f10(5, 1.2, 0.2, 2.0)], [f10(6, 1.5, 0.2, 2.0)], ["*NODE"] + more + ["*ELEMENT_SPH"] + [el(201 + i, 5 + i % 2) + "%16s" % "1.0E-09" for i in range(8)] + steel),
        "*SECTION_SHELL": ("*SECTION_SHELL", [f10(5, 2), f10(0.5)], [f10(6, 16), f10(0.7)], ["*ELEMENT_SHELL", el(21, 5, 1, 2, 3, 4), el(22, 6, 5, 6, 7, 8)] + steel),
        "*SECTION_SOLID": ("*SECTION_SOLID", [f10(5, 1)], [f10(6, -1)], ["*NODE"] + more + ["*ELEMENT_SOLID", el(22, 6, *range(201, 209))] + steel),
        "*SECTION_TSHELL": ("*SECTION_TSHELL", [f10(5, 1, 1.0, 2)], [f10(6, 1, 1.0, 3)], ["*NODE"] + more + ["*ELEMENT_TSHELL", el(22, 6, *range(201, 209))] + steel),
    }
    free = lambda rows: [",".join(x for x in cells(l)).rstrip(",") if not l.startswith(("SECTION", "OPT")) else l for l in rows]
    val = lambda l: tuple(float("%.6g" % float(x)) if x.strip() and x.strip()[0] in "-.0123456789" else x.strip() for x in (l.split(",") if "," in l else cells(l)))
    for name, (kw, one, two, rest) in cases.items():
        parts = ["*PART", "p", f10(5, 5, 9), "*PART", "q", f10(6, 6, 9)]
        got = {}
        for form, cards in (("갈라서", [kw] + one + [kw] + two), ("겹쳐서", [kw] + one + two), ("제목마다", [kw + "_TITLE", "first"] + one + ["second"] + two), ("쉼표로", [kw] + free(one) + free(two))):
            rc, o, _ = run(BASE + parts + cards + rest)
            rows = [] if o is None else [tuple(v for v in val(l)) for k, b in o.blocks if k in (kw, kw + "_TITLE") for l in b if l not in ("first", "second") and l.strip()]
            rows = [r[:len(r) - next((i for i, v in enumerate(reversed(r)) if v not in ("", 0.0)), len(r))] for r in rows]
            why = {k: run.why(k) for k in ("*PART",)}
            got[form] = (rc, rows, run.cls(kw + ("_TITLE" if form == "제목마다" else "")) , why)
        for form in ("겹쳐서", "제목마다", "쉼표로"):
            check("★%s 두 벌을 %s — 갈라 적은 덱과 같다" % (name, form), got[form] == got["갈라서"] and len(got[form][1]) >= len(one + two) - 1, (got["갈라서"], got[form]))
    elbow = ["*ELEMENT_SHELL", el(21, 5, 1, 2, 3, 4), "*ELEMENT_BEAM", el(22, 6, 5, 6, 7)] + steel + ["*SECTION_BEAM", f10(6, 14, 1.0, 2), f10(2.0, 0.2), f10(5.0, 1, 0), "*SECTION_SHELL", f10(5, 16), f10(0.7)]
    rc, o, _ = run(BASE + parts + elbow)
    check("★엘보 보(ELFORM 14)의 압력을 다음 묶음의 SECID 로 읽지 않는다", "두 번 정의" not in run.why("*SECTION_SHELL") and "앞 정의" not in run.why("*SECTION_SHELL") and run.cls("*SECTION_SHELL") != "dropped", (run.cls("*SECTION_SHELL"), run.why("*SECTION_SHELL")))
    rc, o, _ = run(BASE + parts + ["*SECTION_BEAM"] + cases["*SECTION_BEAM 1(네모)"][1] + cases["*SECTION_BEAM 1(네모)"][2] + beams + steel)
    check("겹쳐 적은 두 섹션은 저마다 한 번 정의된 것이다", "두 번 정의" not in run.why("*SECTION_BEAM"), run.why("*SECTION_BEAM"))
    rc, o, _ = run(BASE + parts + ["*SECTION_BEAM", f10(6, 1, 1.0, 2, 0), f10(1.0, 1.0, 3.0, 3.0), "*SECTION_BEAM"] + cases["*SECTION_BEAM 1(네모)"][1] + cases["*SECTION_BEAM 1(네모)"][2] + beams + steel)
    check("★앞에 있는 SECID 를 겹쳐 적은 둘째 묶음이 다시 정의하면 앞의 것을 쓴다", "두 번 정의" not in run.why("*SECTION_BEAM") and "앞 정의를 썼다" in run.why("*SECTION_BEAM", 1), (run.why("*SECTION_BEAM"), run.why("*SECTION_BEAM", 1)))


def commas(run):
    """쉼표로 적은 카드 — starter 가 다르게 읽는 것은 고정 칸으로(검토 F-1 · F-2). 값은 표준 폭으로 적은 덱의 것과 같아야 한다."""
    print("V 쉼표로 적은 카드")
    free = lambda rows, skip=0: rows[:skip] + [",".join(cells(l)).rstrip(",") for l in rows[skip:]]
    val = lambda rows: [[float(x) if x[:1] in "-.0123456789" and x else x for x in cells(l)] for l in rows]
    trim = lambda rows: [r[:max([i + 1 for i, x in enumerate(r) if x not in ("", 0.0)] or [0])] for r in rows]
    skin = ["*NODE"] + [node(71 + i, 30 + c[0], c[1], 0) for i, c in enumerate(CUBE[:4])] + ["*ELEMENT_SHELL", el(51, 5, 71, 72, 73, 74)]
    rate = ["*MAT_PIECEWISE_LINEAR_PLASTICITY", f10(4, "2.7E-09", "7.0E+04", 0.33, 200.0), f10(0.0), f10(0.0), f10(0.0)]
    cases = (("*DEFINE_FRICTION", 0, [f10(3, 0.1, 0.05, 1.0), f10(1, 2, 0.3, 0.2)], ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(0, 0, 0, 0), f10(-2.0), f10(1.0, 1.0)]),
             ("*DEFINE_FRICTION_TITLE", 1, ["steel, on foam", f10(3, 0.1, 0.05, 1.0), f10(1, 2, 0.3, 0.2)], ["*CONTACT_AUTOMATIC_SINGLE_SURFACE", f10(0, 0, 0, 0), f10(-2.0), f10(1.0, 1.0)]),
             ("*DEFINE_TRANSFORMATION", 0, [f10(5), f10("TRANSL", 1.0, 2.0, 3.0), f10("ROTATE", 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 90.0)], ["*SET_NODE_LIST", f10(7), f10(1, 2), "*NODE_TRANSFORM", f10(5, 7)]),
             ("*PART_COMPOSITE", 1, ["ply, one", f10(5, 2, 0.8333), f10(4, 0.5, 0.0, 0, 4, 0.7, 30.0, 0), f10(4, 0.2, 60.0, 0)], skin + rate),
             ("*PART_COMPOSITE_CONTACT", 1, ["ply", f10(5, 2, 0.8333), f10(0.1, 0.05, 1.0), f10(4, 0.5, 0.0, 0, 4, 0.7, 30.0, 0)], skin + rate))
    for kw, skip, rows, rest in cases:
        got = [run(TWO + rest + [kw] + r)[1] for r in (rows, free(rows, skip))]
        want, r = [first(o, kw) if o else [] for o in got]
        check("★쉼표로 적은 %s — 고정 칸으로, 표준 폭의 덱과 같은 값" % kw, r and r[:skip] == rows[:skip] and not any("," in l for l in r[skip:]) and trim(val(r[skip:])) == trim(val(want[skip:])) and run.cls(kw) in ("exact", "approx"), (want, r))
    rc, o, _ = run(TWO + ["*DEFINE_TRANSFORMATION", "5", "TRANSL,1.23456789012,2.0,3.0", "*SET_NODE_LIST", f10(7), f10(1, 2), "*NODE_TRANSFORM", f10(5, 7)])
    check("★쉼표로 적은 값의 자릿수가 칸에 들지 않으면 줄였다고 말한다", run.cls("*DEFINE_TRANSFORMATION") == "approx" and "자릿수" in run.why("*DEFINE_TRANSFORMATION"), run.why("*DEFINE_TRANSFORMATION"))
    # 요소 줄 — 쉼표여도 절점의 차례는 고친다
    tri = lambda *c: ["*PART", "t", f10(7, 7, 1), "*SECTION_SHELL", f10(7, 2), f10(0.5), "*ELEMENT_SHELL", ",".join(str(x) for x in c)]
    for name, c, want in (("첫 절점을 넷째에 다시 적은", (71, 7, 1, 2, 3, 1), [71, 7, 1, 2, 3, 3]), ("넷째가 0 인", (71, 7, 1, 2, 3, 0), [71, 7, 1, 2, 3, 3]), ("넷째가 빈", (71, 7, 1, 2, 3), [71, 7, 1, 2, 3, 3]), ("사각인", (71, 7, 1, 2, 3, 4), [71, 7, 1, 2, 3, 4])):
        rc, o, _ = run(BASE + tri(*c))
        r = [x for x in (o.of("*ELEMENT_SHELL") or [[""]])[0]]
        check("★쉼표로 적은 삼각 셸 — %s 줄" % name, [int(x) for x in (r[0].split(",") if "," in r[0] else cells(r[0], 8)) if x] == want, r)
    check("쉼표로 적은 줄은 칸이 밀린 줄이 아니다", run.cls("*ELEMENT_SHELL") == "exact", run.why("*ELEMENT_SHELL"))
    n = [100000001 + i for i in range(3)]
    rc, o, _ = run(BASE + ["*NODE"] + ["%d,%d.0,%d.0,0.0" % (x, 20 + i % 2, i // 2) for i, x in enumerate(n)] + tri(71, 7, *n))
    r = [x for x in (o.of("*ELEMENT_SHELL") if o else None) or [[""]]][0]
    check("★쉼표로 적은 삼각 셸 — 여덟 자리를 넘는 번호는 쉼표로 가른 채다", [int(x) for x in r[0].split(",") if x.strip()] == [71, 7, *n, n[2]] if "," in r[0] else False, (rc, r))


def frictions(run):
    print("W 마찰표 — 접촉 하나에만 걸리고 나머지 접촉의 마찰은 말없이 사라진다")
    F, S, D = "*DEFINE_FRICTION", "*CONTACT_AUTOMATIC_SINGLE_SURFACE", "*CONTACT_AUTOMATIC_SURFACE_TO_SURFACE"
    head, pair = f10(3, 0.1, 0.05, 1.0), f10(1, 2, 0.3, 0.2)
    T3, T7 = [F, head, pair], [F, f10(7, 0.4, 0.3), f10(1, 2, 0.6, 0.5)]
    touch = lambda fs, fd=0, kw=S: [kw, f10(1, 2, 3, 3) if kw != S else f10(0, 0, 0, 0), f10(fs, fd), f10(1.0, 1.0)]
    nums = lambda l: [float(x or 0) for x in (cells(l) + [""] * 3)[:3]]
    def one(*cards, base=TWO, **k):
        rc, o, _ = run(base + [l for c in cards for l in c], **k)
        return rc, o
    rows = lambda o, kw=S: [b[1] for b in o.of(kw)]
    rc, o = one(touch(-2.0), T3)
    check("★마찰표와 그것을 쓰는 접촉 하나 — 둘 다 그대로 둔다", o.of(F) == [T3[1:]] and rows(o) == [f10(-2.0, 0)] and run.cls(F) == "exact" and "마찰" not in run.why(S), (o.of(F), rows(o), run.cls(F), run.why(S)))
    rc, o = one(touch(-2.0), touch(-2.0, kw=D), T3)
    check("★표 하나를 접촉 둘이 쓴다 — 뒤의 접촉에는 표의 기본값을 적고 짝마다의 마찰을 잃는다고 말한다", rows(o) == [f10(-2.0, 0)] and nums(rows(o, D)[0]) == [0.1, 0.05, 1.0] and run.cls(D) == "dropped" and "마찰표 3" in run.why(D) and "마찰" not in run.why(S), (rows(o, D), run.why(D)))
    rc, o = one(touch(-2.0), touch(-2.0, kw=D), [F, head])
    check("★짝이 없는 마찰표 — 값을 두 접촉에 적는다(잃는 것이 없다)", nums(rows(o)[0]) == nums(rows(o, D)[0]) == [0.1, 0.05, 1.0] and run.cls(S) == run.cls(D) == "approx" and "마찰표 3" in run.why(S), (rows(o), run.why(S)))
    rc, o = one(touch(-2.0), touch(-2.0, kw=D), [F, head, f10(1, 99, 0.3, 0.2)])
    check("짝이 모두 빠진 마찰표도 짝이 없는 표다", nums(rows(o)[0]) == nums(rows(o, D)[0]) == [0.1, 0.05, 1.0] and run.cls(D) == "approx", (rows(o), run.why(D)))
    rc, o = one(touch(-2.0, 7), touch(-2.0, 3, D), T3, T7)
    check("★표가 둘 — 접촉은 FD 가 가리키는 표의 것을 받는다", rows(o) == [f10(-2.0, 7)] and nums(rows(o, D)[0]) == [0.1, 0.05, 1.0] and "마찰표 3" in run.why(D), (rows(o), rows(o, D), run.why(D)))
    rc, o = one(touch(-2.0, 3), T3, [F, f10(3, 0.4, 0.3), f10(1, 2, 0.6, 0.5)])
    check("같은 번호의 표가 둘이면 접촉에 앞 표의 기본값을 적고 말한다", nums(rows(o)[0]) == [0.1, 0.05, 1.0] and run.cls(S) == "dropped" and "마찰표 3" in run.why(S), (rows(o), run.why(S)))
    bad = [F, f10(7, "&none", 0.3), f10(1, 2, 0.6, 0.5)]
    for name, cards, word in (("FD 가 가리키는 표가 없다", (touch(-2.0, 9), T3, T7), "마찰표 9"), ("표가 덱에 없다", (touch(-2.0),), "마찰표"), ("표를 옮기지 못했다", (touch(-2.0), bad), "마찰표 7"),
                              ("가리키는 표를 옮기지 못했다 — 남은 표를 대신 쓰지 않는다", (touch(-2.0, 7), T3, bad), "마찰표 7"),
                              ("파트마다의 마찰(-1)", (touch(-1.0),), "*PART_CONTACT"), ("압력 · 속도의 표(2)", (touch(2.0, 7),), "FS 2")):
        rc, o = one(*cards)
        check("★%s — 마찰 없이 적고 말한다" % name, nums(rows(o)[0]) == [0, 0, 0] and run.cls(S) == "dropped" and word in run.why(S), (rows(o), run.why(S)))
    rc, o = one(touch(-2.0, kw="*CONTACT_TIED_SURFACE_TO_SURFACE"), touch(-2.0), T3)
    check("묶음의 FS 는 마찰이 아니다 — 표는 벌점 접촉이 쓴다", rows(o, "*CONTACT_TIED_SURFACE_TO_SURFACE") == [f10(-2.0, 0)] and rows(o) == [f10(-2.0, 0)], (rows(o),))
    # 짝의 줄
    sets = ["*SET_PART_LIST", f10(4), f10(1), "*SET_PART_LIST", f10(5), f10(2)]
    for name, h, line, cls in (("없는 파트", head, f10(1, 99, 0.3, 0.2), "dropped"), ("없는 파트 세트", head, f10(4, 99, 0.3, 0.2, 0.0, 0.0, "PSET", "PSET"), "dropped"), ("없는 파트(ICNEP 1 — LS-DYNA 도 지나간다)", f10(3, 0.1, 0.05, 1.0, 0.0, 1), f10(1, 99, 0.3, 0.2), "exact")):
        rc, o = one(sets, touch(-2.0), [F, h, line, pair])
        check("★%s 를 쓰는 짝은 그 줄만 뺀다(starter 오류 1590)" % name, o.of(F) == [[h, pair]] and run.cls(F) == cls and "99" in run.why(F), (o.of(F), run.cls(F), run.why(F)))
    good = f10(4, 5, 0.3, 0.2, 0.0, 0.0, "PSET", "PSET")
    rc, o = one(sets, touch(-2.0), [F, head, good])
    check("★파트 세트의 짝은 그대로 둔다", o.of(F) == [[head, good]] and run.cls(F) == "exact", (o.of(F), run.why(F)))
    mixed = f10(4, 2, 0.3, 0.2, 0.0, 0.0, "PSET", "PART")
    rc, o = one(sets, touch(-2.0), [F, head, mixed])
    check("한쪽만 파트 세트인 짝 — 쪽마다 제 꼴로 찾는다", o.of(F) == [[head, mixed]] and run.cls(F) == "exact", (o.of(F), run.why(F)))
    for name, line in (("소문자로 적은", f10(4, 5, 0.3, 0.2, 0.0, 0.0, "pset", "pset")), ("쉼표로 적은", "4,5,0.3,0.2,0,0,PSET,PSET")):
        rc, o = one(sets, touch(-2.0), [F, head, line])
        check("★%s PSET — starter 가 읽는 꼴로 다시 적는다" % name, [cells(l) for l in first(o, F)[1:]] == [["4", "5", "0.3", "0.2", "0", "0", "PSET", "PSET"]] and "," not in first(o, F)[1] and run.cls(F) == "exact", o.of(F))
    rc, o = one(touch(-2.0), [F, f10(3, 0.1, 0.05, 1.0, 9.0), f10(1, 2, 0.3, 0.2, 0.0, 8.0)])
    check("★점성 마찰의 위 한계(VC)는 읽히지 않는다고 말한다", run.cls(F) == "approx" and "VC_D 9" in run.why(F) and "VC 8" in run.why(F), run.why(F))
    rc, o = one(touch(-2.0), [F + "_TITLE", "steel on foam", head, pair])
    check("★제목이 붙은 마찰표도", o.of(F + "_TITLE") == [["steel on foam", head, pair]] and run.cls(F + "_TITLE") == "exact", o.keys())
    rc, o = one(longer(touch(-2.0) + touch(-2.0, kw=D) + T3), base=longer(TWO), head="*KEYWORD LONG=Y")
    check("★LONG 덱의 접촉에도 제 칸에 적는다", [float(x) for x in cells(rows(o, D)[0], 20)[:3]] == [0.1, 0.05, 1.0], rows(o, D))


def particles(run):
    print("X 입자(SPH) — starter 가 읽는 NID · PID · 질량으로 남기고, 읽지 못할 입자는 뺀다")
    E, P = "*ELEMENT_SPH", "*SECTION_SPH"
    row = lambda n, m="1.0E-09", p=8, *end: el(n, p) + "%16s" % m + el(*end)
    def one(rows, sec=(8, 1.2, 0.2, 2.0), mat=("*MAT_ELASTIC", f10(9, "7.85E-09", 2.1e5, 0.3)), part=(8, 8, 9), kw=E, sname=P, base=BASE, wide=False, extra=(), **k):
        lines = base + ["*NODE"] + [node(700 + i, 50 + i, 0, 0) for i in range(4)] + [kw] + rows + ["*PART", "bird", f10(*part), sname] + [f10(*sec)] + list(mat) + list(extra)
        rc, o, _ = run(longer(lines) if wide else lines, **k)
        return rc, o
    two = [row(700), row(701)]
    at = lambda l, i: (cells(l) + [""] * 8)[i]
    cslh = lambda o, kw=P, i=0: float(at(first(o, kw)[i], 1) or 0)
    bird = lambda o: ((o.of("*PART") if o else []) + [["", ""]] * 2)[1][1]
    rc, o = one(two)
    check("★입자와 그 섹션 · 파트를 그대로 남긴다", rc == 3 and o.of(E) == [two] and o.of(P) == [[f10(8, 1.2, 0.2, 2.0)]] and run.cls(E) == "exact" and run.cls(P) == "approx" and "읽지 않는 칸" not in run.why(P), (rc, o and o.of(E), run.why(E), run.why(P)))
    check("입자의 재질 카드를 그대로 쓴다", o is not None and len(o.of("*MAT_ELASTIC")) == 2 and run.cls("*MAT_ELASTIC", 1) == "exact", o and o.keys())
    rc, o = one(two, (8, 1.1, 0.5, 3.0, 0.0, 1.0, 0.1, 2))
    check("★읽지 않는 섹션 칸을 말한다", all(x in run.why(P) for x in ("CSLH 1.1", "HMIN 0.5", "HMAX 3", "DEATH 1", "START 0.1", "SPHKERN 2")), run.why(P))
    rc, o = one(two, (8,))
    check("★빈 CSLH 는 기본값 1.2 로 적는다(starter 는 빈 칸이면 다듬기 길이를 붙박아 둔다)", cslh(o) == 1.2 and "CSLH" in run.why(P), (first(o, P), run.why(P)))
    # 질량
    mass = lambda o: [(int(l[:8]), int(l[8:16]), float(l[16:32])) for b in o.of(E) for l in b] if o else None
    rc, o = one([row(700, "-2.0"), row(701, "2.0E-09")])
    check("★음수로 적은 부피에 재질의 밀도를 곱해 질량으로 적는다(그대로면 입자마다 1)", mass(o) == [(700, 8, 1.57e-8), (701, 8, 2e-9)] and run.cls(E) == "exact" and "부피" in run.why(E), (mass(o), run.why(E)))
    rc, o = one([row(700, "2.0")], kw=E + "_VOLUME")
    check("★부피로 적는 이름(_VOLUME)도", mass(o) == [(700, 8, 1.57e-8)] and run.cls(E + "_VOLUME") == "exact", (o and o.keys(), mass(o), run.why(E + "_VOLUME")))
    MR = "*MAT_MOONEY-RIVLIN_RUBBER"
    rubber = lambda ro: (MR, f10(9, ro, 0.495, 0.5, 0.1), f10(0.0))
    rc, o = one([row(700, "2.0")], kw=E + "_VOLUME", mat=rubber("1.0E-09"))
    check("★탄성 계수의 표에 없는 재질이어도 밀도는 카드에서 읽는다", mass(o) == [(700, 8, 2e-9)] and run.cls(E + "_VOLUME") == "exact", (mass(o), run.why(E + "_VOLUME")))
    rc, o = one([row(700, "2.0")], kw=E + "_VOLUME", mat=(MR + "_TITLE", "gel, soft") + rubber("1.0E-09")[1:])
    check("★제목이 붙은 재질에서도", mass(o) == [(700, 8, 2e-9)], (mass(o), run.why(E + "_VOLUME")))
    rc, o = one([row(700, "2.0"), row(701, "2.0")], kw=E + "_VOLUME", mat=rubber("0.0"))
    check("★밀도를 읽지 못하면 질량이 없다고 하지 않고 어느 재질의 밀도인지 말한다", not mass(o) and run.cls(E + "_VOLUME") == "dropped" and "밀도(RO)" in run.why(E + "_VOLUME") and "재질 9" in run.why(E + "_VOLUME") and "질량(MASS)이 없는" not in run.why(E + "_VOLUME"), run.why(E + "_VOLUME"))
    rc, o = one([row(700, "0.0"), row(701)])
    check("★질량이 없는 입자는 빼고 말한다", mass(o) == [(701, 8, 1e-9)] and run.cls(E) == "dropped" and "질량" in run.why(E), (mass(o), run.why(E)))
    rc, o = one([row(700, "1.0E-09", 8, 702)])
    check("★NEND 까지의 입자를 하나씩 적는다(starter 는 이 칸을 읽지 않는다)", mass(o) == [(n, 8, 1e-9) for n in (700, 701, 702)] and run.cls(E) == "exact" and "NEND" in run.why(E), (mass(o), run.why(E)))
    # 서지 않는 입자
    for name, bad, word in (("절점", row(799), "절점"), ("파트", row(702, "1.0E-09", 88), "*PART 88"), ("입자 섹션", row(702, "1.0E-09", 1), "*SECTION_SPH")):
        rc, o = one(two + [bad])
        check("★%s — 없는 입자는 그 줄만 뺀다(starter 가 멈추거나 다른 파트에 붙인다)" % name, o is not None and o.of(E) == [two] and run.cls(E) == "dropped" and word in run.why(E), (o and o.of(E), run.why(E)))
    rc, o = one(two, (8, 1.2, 0.2, 2.0), sname=P + "_INTERACTION")
    check("★섹션을 옮기지 못하면 입자도 파트도 뺀다", o is not None and not o.of(E) and len(o.of("*PART")) == 1 and run.cls(E) == "dropped", (o and o.keys(), run.why(E)))
    rc, o = one(two, part=(8, 8, 99))
    check("★재질이 덱에 없는 파트의 입자도 뺀다 — 까닭은 섹션이 아니라 파트다", o is not None and not o.of(E) and len(o.of("*PART")) == 1 and run.cls(E) == "dropped" and "파트 8 이 빠져" in run.why(E), (o and o.keys(), run.why(E)))
    # 재질
    M24 = "*MAT_PIECEWISE_LINEAR_PLASTICITY"
    rc, o = one(two, mat=(M24, f10(9, "7.85E-09", 2.1e5, 0.3, 300.0), f10(0.0), f10(0.0), f10(0.0)))
    check("★입자에 쓰면 starter 가 멈추는 재질은 탄성으로 대신한다", rc == 3 and not o.of(M24) and [cells(b[0])[0] for b in o.of("*MAT_ELASTIC")] == ["1", "9"] and o.of(E) == [two] and run.cls(M24) == "dropped" and "입자" in run.why(M24), (rc, o and o.keys(), run.why(M24)))
    JC = "*MAT_JOHNSON_COOK"
    rc, o = one(two, part=(8, 8, 9, 6), mat=(JC, f10(9, "7.85E-09", 8.0e4, 2.1e5, 0.3), f10(300.0, 500.0, 0.3, 0.01, 1.0, 1500.0, 20.0, 1.0), f10("4.5E+08"), f10(0.0), "*EOS_GRUNEISEN", f10(6, 3900.0, 1.49), f10(0.0)))
    check("입자의 상태식은 그대로 쓴다", rc == 3 and o.of(JC) and at(bird(o), 3) == "6" and o.of("*EOS_GRUNEISEN"), o and o.of("*PART"))
    GV = "*MAT_GENERAL_VISCOELASTIC"
    rc, o = one(two, mat=(GV, f10(9, "1.0E-09", 2000.0), f10(0), f10(10.0, 100.0), f10(1.0, 0.0)))
    check("★입자의 일반 점탄성 재질은 초탄성 식으로 바꾸지 않는다(오류 3046)", o is not None and o.of(GV) and not o.of("*MAT_HYPERELASTIC_RUBBER") and "입자" in run.why(GV), (o and o.keys(), run.why(GV)))
    rc, o = one(two, part=(8, 8, 9, 0, 3), extra=["*HOURGLASS", f10(3, 4, 0.03)])
    check("★입자 파트의 HGID 는 0 으로 — starter 는 그 계수를 다듬기 길이로 읽는다", at(bird(o), 4) == "0" and "HGID" in run.why("*PART", 1), (o and o.of("*PART"), run.why("*PART", 1)))
    rc, o = one(two, (8, 1.2, 0.2, 2.0, 1.3))
    free = run.why(P)
    rc, o = one(two, (8, 1.2, 0.2, 2.0, 1.3), extra=["*CONTROL_HOURGLASS", f10(4, 0.05)])
    check("★*CONTROL_HOURGLASS 가 지우는 SPHINI 를 말한다", "SPHINI 1.3" in run.why(P) and "SPHINI 1.3" not in free, (free, run.why(P)))
    # 접촉 — 입자는 절점 쪽(NODES_TO_SURFACE 의 SURFA)과 묶음에서만 닿는다. 다른 접촉은 입자를 말없이 지나가고, 입자만 든 면은 starter 를 멈추기도 한다(엔진으로 재 봄)
    cards = lambda kw, *a: ["*CONTACT_" + kw, f10(*a), f10(0.0), f10(1.0, 1.0)]
    only, both = ["*SET_PART_LIST", f10(4), f10(8)], ["*SET_PART_LIST", f10(4), f10(1, 8)]
    for name, kw, rows in (("면 대 면", "AUTOMATIC_SURFACE_TO_SURFACE", cards("AUTOMATIC_SURFACE_TO_SURFACE", 8, 1, 3, 3)), ("한 방향(파트 세트)", "AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE", only + cards("AUTOMATIC_ONE_WAY_SURFACE_TO_SURFACE", 4, 1, 2, 3)),
                           ("SURFB 가 입자", "AUTOMATIC_NODES_TO_SURFACE", cards("AUTOMATIC_NODES_TO_SURFACE", 1, 8, 3, 3)), ("자기 접촉", "AUTOMATIC_SINGLE_SURFACE", cards("AUTOMATIC_SINGLE_SURFACE", 8, 0, 3)),
                           ("솔리드를 모두 뺀 제외 세트", "AUTOMATIC_GENERAL", ["*SET_PART_LIST", f10(4), f10(1)] + cards("AUTOMATIC_GENERAL", 4, 0, 6))):
        rc, o = one(two, extra=rows)
        check("★입자만 든 면의 접촉(%s)은 빼고 말한다" % name, o is not None and "*CONTACT_" + kw not in o.keys() and run.cls("*CONTACT_" + kw) == "dropped" and "NODES_TO_SURFACE" in run.why("*CONTACT_" + kw), (o and o.keys(), run.why("*CONTACT_" + kw)))
    for name, kw, rows, grade in (("온 모델의 자기 접촉", "AUTOMATIC_SINGLE_SURFACE", cards("AUTOMATIC_SINGLE_SURFACE", 0), "approx"), ("입자를 빼지 않은 제외 세트", "AUTOMATIC_GENERAL", ["*SET_PART_LIST", f10(4), f10(77)] + cards("AUTOMATIC_GENERAL", 4, 0, 6), "approx"),
                                  ("입자와 솔리드의 파트 세트", "AUTOMATIC_SURFACE_TO_SURFACE", both + cards("AUTOMATIC_SURFACE_TO_SURFACE", 4, 1, 2, 3), "dropped")):
        rc, o = one(two, extra=rows)
        check("★입자가 든 접촉(%s)은 두고 입자가 닿지 않는다고 말한다" % name, o is not None and "*CONTACT_" + kw in o.keys() and run.cls("*CONTACT_" + kw) == grade and "입자" in run.why("*CONTACT_" + kw), (o and o.keys(), run.cls("*CONTACT_" + kw), run.why("*CONTACT_" + kw)))
    for name, kw, rows in (("절점 대 면", "AUTOMATIC_NODES_TO_SURFACE", cards("AUTOMATIC_NODES_TO_SURFACE", 8, 1, 3, 3)), ("입자와 솔리드의 절점", "ERODING_NODES_TO_SURFACE", both + cards("ERODING_NODES_TO_SURFACE", 4, 1, 2, 3) + [f10(0, 1, 0)]), ("묶음", "TIED_SURFACE_TO_SURFACE", cards("TIED_SURFACE_TO_SURFACE", 8, 1, 3, 3)),
                           ("입자를 뺀 세트", "AUTOMATIC_GENERAL", only + cards("AUTOMATIC_GENERAL", 4, 0, 6)), ("입자 없는 파트", "AUTOMATIC_SINGLE_SURFACE", cards("AUTOMATIC_SINGLE_SURFACE", 1, 0, 3)),
                           ("자기 접촉의 안 쓰는 SURFB", "AUTOMATIC_SINGLE_SURFACE", cards("AUTOMATIC_SINGLE_SURFACE", 1, 8, 3, 3)), ("빠진 입자 파트", "AUTOMATIC_SINGLE_SURFACE", cards("AUTOMATIC_SINGLE_SURFACE", 0))):
        rc, o = one(two, extra=rows, part=(8, 8, 99) if name == "빠진 입자 파트" else (8, 8, 9))
        check("입자가 닿는 · 들지 않은 접촉(%s)에는 말하지 않는다" % name, o is not None and any(k.startswith("*CONTACT_") for k in o.keys()) and "입자" not in run.why("*CONTACT_" + kw), (o and o.keys(), run.why("*CONTACT_" + kw)))
    # 꼴
    rc, o = one(["700,8,-2.0", "701,8,1.0E-09"])
    check("★쉼표로 적은 입자", mass(o) == [(700, 8, 1.57e-8), (701, 8, 1e-9)], o and o.of(E))
    rc, o = one([row(700, "-2.0"), row(701)], wide=True, head="*KEYWORD LONG=Y")
    check("★LONG 덱의 입자", o is not None and [[float(x) for x in cells(l, 20)[:3]] for l in first(o, E)[:2]] == [[700, 8, 1.57e-8], [701, 8, 1e-9]], o and o.of(E))
    rc, o = one([el(700) + "%8s%16s" % ("&p", "&m")], extra=["*PARAMETER", f10("I p", 8, "R m", "3.0E-09")])
    check("★변수로 적은 칸", mass(o) == [(700, 8, 3e-9)], o and o.of(E))
    rc, o = run(BASE + ["*NODE", node(700, 50, 0, 0), E, row(700), "*PART", "bird", f10(8, 8, 1), P + "_TITLE", "soft", f10(8)])[:2]
    check("★제목이 붙은 섹션", o is not None and [at(l, 0) for l in first(o, P + "_TITLE")[:2]] == ["soft", "8"] and mass(o) == [(700, 8, 1e-9)] and cslh(o, P + "_TITLE", 1) == 1.2, o and o.of(P + "_TITLE"))


def erosion(run):
    print("Y 파손 · 모래시계 · 두께 셸 — 남기는 카드의 읽지 않는 칸")
    A = "*MAT_ADD_EROSION"
    num = lambda l: [float(x or 0) for x in (cells(l) + [""] * 8)[:8]]
    def one(*rows, base=BASE, wide=False):
        lines = base + CURVES + [A] + list(rows)
        rc, o, _ = run(longer(lines) if wide else lines, **({"head": "*KEYWORD LONG=Y"} if wide else {}))
        return o.of(A)[0] if o and o.of(A) else [""] * 5
    plain = [f10(1, 0.0, 100.0, -0.2, 0.3, 0.1, 1.0, 1.0), f10(-50.0, 200.0, 300.0, 0.4, 0.2, 0.0, 0.0, 1.0)]
    check("파손값만 있는 카드는 그대로 둔다", one(*plain) == plain and run.cls(A) == "approx" and "읽지 않는" not in run.why(A), run.why(A))
    check("★여러 적분점의 솔리드에 NUMFIP 이 듣지 않는다고 말한다", "NUMFIP" in run.why(A), run.why(A))
    r = one(f10(1, 1234.0, 1234.0, 1234.0, 0.3, 1234.0), f10(0.0, 1234.0, 300.0, 1234.0, 1234.0, 1234.0, 1234.0, 1234.0))
    check("★제외 번호(EXCL)를 적은 칸을 비운다 — 그대로면 그 번호가 파손값이 된다(1234 MPa 에서 깨진다)", num(r[0]) == [1, 0, 0, 0, 0.3, 0, 0, 0] and num(r[1])[1:] == [0, 300, 0, 0, 0, 0, 0] and "EXCL" in run.why(A), (r, run.why(A)))
    check("★그때 0 으로 적은 MNPRES 는 「인장 압력에서 파손」 이라 아주 작은 음수로", -1e-6 < num(r[1])[0] < 0 and run.cls(A) == "approx", (r, run.cls(A)))
    r = one(f10(1, 1234.0, 1234.0, 1234.0, 0.0, 1234.0), f10(1234.0, 0.0, 300.0, 1234.0, 1234.0, 1234.0, 1234.0, 1234.0))
    check("★그때 0 으로 적은 다른 조건은 옮기지 못했다고 말한다", num(r[1])[0] == 0 and run.cls(A) == "dropped" and "EFFEPS" in run.why(A) and "SIGP1" in run.why(A) and "SIGVM" not in run.why(A), (r, run.why(A)))
    r = one(f10(1, 0.0, 100.0), f10(0.0, -5.0, -5.0, -5.0))
    check("★SIGP1 을 곡선으로 주면 그 조건을 뺀다 — 곡선 번호가 응력(5 MPa)으로 읽힌다", num(r[1]) == [0, 0, -5, -5, 0, 0, 0, 0] and run.cls(A) == "dropped" and "SIGP1" in run.why(A) and "곡선 5" in run.why(A), (r, run.why(A)))
    r = one(*plain, f10(0, 0, 0, 0, 0, 0, 0, 5), f10(5, 20, 0.3, 2.0, 1.5), f10("1.0E-05", 0.7))
    check("★읽히지 않는 파손 조건(LCFLD · ENGCRT)은 dropped 로, 나머지 칸도 말한다", run.cls(A) == "dropped" and all(x in run.why(A) for x in ("LCFLD 5", "ENGCRT 2", "RADCRT 1.5", "DTEFLT", "VOLFRAC 0.7")) and "EPSTHIN" not in run.why(A) and "LCREGD" not in run.why(A), run.why(A))
    # 손상 모형 — starter 는 IDAM 이 있고 NCS 가 1 이하면 /FAIL/TAB2 · INIEVO 만 만들고 카드 1 · 2 의 파손값을 하나도 읽지 않는다(안쪽 값으로 재 봄)
    model = {1: [f10(1, 1.0, 5, 0.3, 2.0), f10(5, 20, 0.3, 5, 1.5), f10("1.0E-05", 0.7)], -1: [f10(-1, 0.0), f10(0.0, 5), f10(0.0, 0.0, 0.1)]}
    for idam, rows in model.items():
        one(f10(1, 1234.0, 100.0, 1234.0, 0.3), f10(0.0, 1234.0, 300.0), *rows)
        check("★손상 모형(IDAM %d)과 함께 적은 파손값은 읽히지 않는다고 말한다" % idam, run.cls(A) == "dropped" and all(x in run.why(A) for x in ("IDAM %d" % idam, "MXPRES 100", "EFFEPS 0.3", "SIGVM 300")) and "SIGP1" not in run.why(A) and "MNEPS" not in run.why(A), run.why(A))
        check("손상 모형(IDAM %d)의 줄은 칸의 뜻이 다르다 — 파손 조건의 이름으로 말하지 않는다" % idam, all(x not in run.why(A) for x in ("LCFLD", "ENGCRT", "RADCRT", "VOLFRAC")), run.why(A))
        one(f10(1), f10(0.0), *rows)
        check("손상 모형(IDAM %d)뿐인 카드 — 손상 법칙의 이름을 대고, 못 읽은 파손값은 없다" % idam, run.cls(A) == "approx" and "/FAIL/TAB2" in run.why(A) and "칸마다는 재지 않았다" in run.why(A), run.why(A))
        one(f10(1, 0.0, 100.0, 0.0, 0.0, 0.0, 0.0, 2.0), f10(0.0, 0.0, 300.0), *rows)
        check("NCS 가 1 보다 크면 파손값도 읽힌다(IDAM %d)" % idam, run.cls(A) == "approx" and "SIGVM" not in run.why(A), run.why(A))
    r = one("1,1234,1234,0.5", "-50,1234")
    check("★쉼표로 적은 카드에서도", [float(x or 0) for x in cells(r[0])[:4]] == [1, 0, 0, 0.5] and [float(x or 0) for x in cells(r[1])[:2]] == [-50, 0], r)
    r = one(f10(1, 1234.0, 1234.0), f10(-50.0, 1234.0), wide=True)
    check("★LONG 덱에서도", [float(x or 0) for x in cells(r[0], 20)[:3]] == [1, 0, 0] and [float(x or 0) for x in cells(r[1], 20)[:2]] == [-50, 0], r)
    # 덱에 없는 곡선 · 재질 — starter 는 그 칸 · 그 카드를 말없이 지나치고, 손상 모형의 LCSDG · P1 · Q1 이면 멈춘다(오류 3000 · 2088 · 2089 — 재 봄)
    def put(l, c, v):
        f = (cells(l) + ["0"] * 8)[:8]
        f[c] = str(v)
        return f10(*f)
    Z, O, D = f10(1, 0.0, 0.0, 0.0, 0.3, 0.0, 1.0, 1.0), f10(*[0] * 8), f10(1, 1.0, 5, 0.3, 2.0, 0.0, 0.0, 0)
    for name, r, c, v, rows in (("SIGVM", 1, 2, -9, [Z, O]), ("MXEPS", 1, 3, -9, [Z, O]), ("LCREGD", 2, 7, 9, [Z, O, O]), ("LCEPS12", 3, 5, 9, [Z, O, O, O]), ("LCEPS13", 3, 6, 9, [Z, O, O, O]), ("LCEPSMX", 3, 7, 9, [Z, O, O, O]),
                                ("ECRIT", 2, 3, -9, [Z, O, D, O]), ("FADEXP", 2, 6, -9, [Z, O, D, O]), ("LCREGD", 2, 7, 9, [Z, O, D, O]), ("LCSRS", 3, 3, 9, [Z, O, D, O])):
        at = lambda v: one(*[put(l, c, v) if i == r else l for i, l in enumerate(rows)])
        model = " · 손상 모형" if D in rows else ""
        g = at(v)
        check("★%s 의 곡선이 덱에 없으면 그 칸을 비우고 말한다%s" % (name, model), num(g[r])[c] == 0 and run.cls(A) == "dropped" and "덱 결함 — 곡선 9 이 덱에 없다(%s)" % name in run.why(A), (g, run.why(A)))
        g = at(5 if v > 0 else -5)
        check("덱에 있는 곡선이면 %s 는 그대로다%s" % (name, model), num(g[r])[c] == (5 if v > 0 else -5) and "덱에 없다" not in run.why(A), (g, run.why(A)))
    for name, rows in (("LCSDG", [Z, O, put(D, 2, 9), O]), ("P1", [Z, O, f10(-1), f10(0.0, 9), f10(0.0, 0.0, 0.1)]), ("Q1", [Z, O, f10(-1), f10(0.0, 5), f10(0.0, 0.0, -9)])):
        g = one(*rows)
        check("★손상 모형의 %s 가 가리키는 곡선이 덱에 없으면 카드를 뺀다 — 그대로면 starter 가 멈춘다" % name, not any(g) and run.cls(A) == "dropped" and all(x in run.why(A) for x in ("곡선 9 이 덱에 없다", name, "멈춘다")), (g, run.why(A)))
    g = one(f10(99, 0.0, 100.0), O)
    check("★MID 가 덱에 없으면 카드를 뺀다 — 그대로면 말없이 사라진다", not any(g) and run.cls(A) == "dropped" and "덱 결함 — 재질 99 이 덱에 없다" in run.why(A), (g, run.why(A)))
    g = one(f10(99, 0.0, 100.0), O, base=BASE + UNSOLVED + ["*MAT_ELASTIC", f10("&nope", "7.85E-09", "2.10E+05", 0.3)])
    check("번호를 풀지 못한 재질이 있으면 없다고 단정하지 않는다", any(g) and "확인하지 못했다" in run.why(A) and "덱에 없다" not in run.why(A), (g, run.why(A)))
    g = one(f10(2, 0.0, 100.0), O, base=BASE[:-2] + [f10(2, "7.85E-09", "2.10E+05", 0.3)] + END)
    check("한 키워드 아래 둘째로 적은 재질도 있는 것이다", any(g) and "덱에 없다" not in run.why(A), (g, run.why(A)))
    g = one(f10(1, -9.0, -9.0, -9.0, 0.3), f10(0.0, -9.0, -9.0, -9.0))
    check("제외 번호와 같은 칸은 곡선 번호가 아니다", num(g[1])[1:4] == [0, 0, 0] and "곡선 9" not in run.why(A), (g, run.why(A)))
    g = one("1,0,0,0,0.3", "0,0,-9")
    check("★쉼표로 적은 카드의 없는 곡선도", float((cells(g[1]) + [""] * 3)[2] or 0) == 0 and "곡선 9 이 덱에 없다(SIGVM)" in run.why(A), (g, run.why(A)))
    g = one(Z, put(O, 2, -9), wide=True)
    check("★LONG 덱의 없는 곡선도", float(cells(g[1], 20)[2] or 0) == 0 and "곡선 9 이 덱에 없다(SIGVM)" in run.why(A), (g, run.why(A)))
    X = "*MAT_ADD_THERMAL_EXPANSION"
    for pid, gone in ((9, True), (1, False)):
        rc, o, _ = run(BASE + CURVES + [X, f10(pid, 5, 1.0)])
        check("★열팽창의 파트가 덱에 없으면 카드를 뺀다 — 그대로면 말없이 사라진다" if gone else "열팽창의 파트가 있으면 그대로다", bool(o.of(X)) != gone and ("파트 9" in run.why(X)) == gone, (o.of(X), run.why(X)))
    H = "*HOURGLASS"
    run(BASE + [H, f10(3, 4, 0.1, 1, 1.5, 0.06, 0.2, 0.3)])
    check("★*HOURGLASS 의 QB · QW 를 말한다", "QB" in run.why(H) and "0.2" in run.why(H) and "QW 0.3" in run.why(H), run.why(H))
    T = "*SECTION_TSHELL"
    run(["*NODE"] + NODES + ["*ELEMENT_TSHELL", el(1, 1, *range(1, 9))] + PART + MAT + END + [T, f10(1, 1, 0.5, 3)])
    check("★*SECTION_TSHELL 의 SHRF 를 말한다", "SHRF 0.5" in run.why(T), run.why(T))


def members(run):
    """세트의 번호 칸 — 글(`abc`)은 starter 가 오류 100103 으로 멈추고 `3x` 는 말없이 3 으로 읽는다. 덱에 없는 절점 · 파트 · 요소는 경고 1902 로 빼고, 세그먼트 세트에 없는 절점이 있으면 오류 1903 으로
    멈춘다(모두 starter 로 재 봄, 2026-12-26). 예전엔 넷 다 `exact` 라 했다"""
    print("Z3 세트의 멤버")
    SPC = ["*BOUNDARY_SPC_SET", f10(11, 0, 1)]
    for cell in ("abc", "3x"):
        rc, o, _ = run(TWO + ["*SET_NODE_LIST", f10(11), f10(1, 2, cell, 4)] + SPC)
        check("★번호 칸의 글 「%s」 — 세트와 그 세트에 건 카드를 빼고 까닭을 말한다" % cell, all(run.cls(k) == "dropped" and k not in o.keys() and w in run.why(k) for k, w in (("*SET_NODE_LIST", "덱 결함"), ("*SET_NODE_LIST", cell), (SPC[0], "세트 11"))), [(run.cls(k), run.why(k)) for k in ("*SET_NODE_LIST", SPC[0])])
    rc, o, _ = run(TWO + ["*SET_NODE_LIST", f10(11), f10(1, 2, 3, 9999)] + SPC)
    check("★일부 절점만 없는 세트 — 몇 개가 빠지는지 말한다", run.cls("*SET_NODE_LIST") == "approx" and "절점 1 개" in run.why("*SET_NODE_LIST") and "1902" in run.why("*SET_NODE_LIST") and SPC[0] in o.keys(), run.why("*SET_NODE_LIST"))
    rc, o, _ = run(TWO + ["*SET_NODE_LIST", f10(11), f10(1, 2, 3)] + SPC)
    check("다 있는 세트는 그대로다", run.cls("*SET_NODE_LIST") == "exact" and o.of("*SET_NODE_LIST") == [[f10(11), f10(1, 2, 3)]], run.why("*SET_NODE_LIST"))
    rc, o, _ = run(TWO + ["*SET_PART_LIST", f10(11), f10(1, 999)] + ["*INITIAL_VELOCITY_GENERATION", f10(11, 1, 0.0, 0.0, 0.0, -4.0), f10(0.0)])
    check("★없는 파트", run.cls("*SET_PART_LIST") == "approx" and "파트 1 개" in run.why("*SET_PART_LIST"), run.why("*SET_PART_LIST"))
    rc, o, _ = run(TWO + ["*SET_SOLID", f10(11), f10(1, 2, 999)])
    check("★없는 요소", run.cls("*SET_SOLID") == "approx" and "요소 1 개" in run.why("*SET_SOLID"), run.why("*SET_SOLID"))
    PRESS = ["*LOAD_SEGMENT_SET", f10(11, 3, 1.0)]
    rc, o, _ = run(TWO + CV + ["*SET_SEGMENT", f10(11), f10(1, 2, 3, 4), f10(5, 6, 7, 9999)] + PRESS)
    check("★없는 절점을 쓰는 세그먼트만 빼고 말한다", run.cls("*SET_SEGMENT") == "approx" and "세그먼트 1 개" in run.why("*SET_SEGMENT") and [cells(l)[:4] for l in first(o, "*SET_SEGMENT")[1:]] == [["1", "2", "3", "4"]] and PRESS[0] in o.keys(),
          (o.of("*SET_SEGMENT"), run.why("*SET_SEGMENT")))
    rc, o, _ = run(TWO + CV + ["*SET_SEGMENT", f10(11), f10(5, 6, 7, 9999)] + PRESS)
    check("★그런 세그먼트뿐이면 세트와 압력을 뺀다", all(k not in o.keys() and run.cls(k) == "dropped" for k in ("*SET_SEGMENT", PRESS[0])), [(k, run.why(k)) for k in ("*SET_SEGMENT", PRESS[0])])
    # 두께 셸은 솔리드 세트에, 안전띠는 보 세트에 든다 — starter 는 경고 1902 를 내지 않는다(재 봄)
    far = ["*NODE"] + [node(i + 101, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)]
    thick = BASE + far + ["*SECTION_TSHELL", f10(9, 1), "*ELEMENT_TSHELL", el(90, 9, *range(101, 109)), "*PART", "ts", f10(9, 9, 1)]
    belt = TWO + ["*SECTION_SEATBELT", f10(8), "*MAT_SEATBELT", f10(8, 1.0, 0, 0), "*ELEMENT_SEATBELT", el(80, 8, 1, 101), "*PART", "sb", f10(8, 8, 8)]
    for name, deck, kw, ids, want in (("솔리드 세트의 두께 셸", thick, "*SET_SOLID", (1, 90), "exact"), ("보 세트의 안전띠", belt, "*SET_BEAM", (80,), "exact"), ("솔리드 세트의 없는 요소", thick, "*SET_SOLID", (1, 90, 999), "approx")):
        run(deck + [kw, f10(11), f10(*ids)])
        check("%s%s — %s" % ("★" if want == "exact" else "", name, "「덱에 없는 요소」 라 하지 않는다" if want == "exact" else "하나만 센다"), run.cls(kw) == want and ("요소 1 개" in run.why(kw)) == (want == "approx"), run.why(kw))
    # LONG 칸 — 열 칸을 넘는 글도 글이다. int 를 넘는 번호는 덱에 없는 번호다(starter 도 경고 1902)
    L20 = lambda *v: "".join("%20s" % x for x in v)
    for cell in ("abcdefghijklm", "3xxxxxxxxxxxx"):
        rc, o, _ = run(TWO + ["*SET_NODE_LIST +", L20(11), L20(1, cell, 3)] + SPC)
        check("★LONG 번호 칸의 글 「%s」" % cell, all(run.cls(k) == "dropped" and k not in o.keys() for k in ("*SET_NODE_LIST", SPC[0])) and cell in run.why("*SET_NODE_LIST"), run.why("*SET_NODE_LIST"))
    for name, rows in (("표준", ["*SET_NODE_LIST", f10(11), f10(1, 2, 9999999999)]), ("LONG", ["*SET_NODE_LIST +", L20(11), L20(1, 2, 99999999999)])):
        run(TWO + rows + SPC)
        check("%s정수의 범위를 넘는 번호(%s)는 덱에 없는 절점으로 센다" % ("" if name == "LONG" else "★", name), run.cls("*SET_NODE_LIST") == "approx" and "절점 1 개" in run.why("*SET_NODE_LIST"), run.why("*SET_NODE_LIST"))
    run(TWO + ["*SET_NODE_LIST +", L20(11), L20(1, 2, "000000000003")] + SPC)
    check("LONG 칸에 0 을 채워 적은 번호는 그 번호다", run.cls("*SET_NODE_LIST") == "exact" and run.cls(SPC[0]) == "exact", run.why("*SET_NODE_LIST"))
    # _GENERAL — 멤버 줄의 번호 칸은 옵션마다 다르다(Vol_I 43-35 ~ 43-37 · 43-55 ~ 43-58)
    row = lambda o, *v: "%-10s" % o + f10(*v)
    N, S = "*SET_NODE_GENERAL", "*SET_SEGMENT_GENERAL"
    for kw, member, use, word in ((N, row("NODE", 1, 2, "abc"), SPC, "abc"), (N, row("NODE", 1, 2, "3x"), SPC, "3x"), (N, row("PART", 1, "abc"), SPC, "abc"), (S, row("SEG", 1, 2, 3, "4x"), PRESS, "4x"), (S, row("PART", 1, "abc"), PRESS, "abc")):
        rc, o, _ = run(TWO + CV + [kw, f10(11), member] + use)
        check("★%s 의 %s 줄에 적은 글 「%s」 — 세트와 그 세트에 건 카드를 뺀다" % (kw, member.split()[0], word), all(run.cls(k) == "dropped" and k not in o.keys() for k in (kw, use[0])) and word in run.why(kw), run.why(kw))
    rc, o, _ = run(TWO + CV + [N, f10(11), row("PART", 1, 77)] + SPC)
    check("★%s 의 없는 파트를 말한다(starter 경고 1902)" % N, run.cls(N) == "approx" and "파트 1 개" in run.why(N) and o.of(N) == [[f10(11), row("PART", 1, 77)]], (o.of(N), run.why(N)))
    rc, o, _ = run(TWO + CV + [S, f10(11), row("SEG", 1, 2, 3, 4), row("SEG", 5, 6, 7, 9999)] + PRESS)
    check("★%s — 없는 절점을 쓰는 SEG 줄만 빼고 말한다(두면 starter 가 오류 1903)" % S, run.cls(S) == "approx" and "세그먼트 1 개" in run.why(S) and o.of(S) == [[f10(11), row("SEG", 1, 2, 3, 4)]] and PRESS[0] in o.keys(), (o.of(S), run.why(S)))
    rc, o, _ = run(TWO + CV + [S, f10(11), row("SEG", 5, 6, 7, 9999)] + PRESS)
    check("★%s — 그런 줄뿐이면 세트와 압력을 뺀다" % S, all(k not in o.keys() and run.cls(k) == "dropped" for k in (S, PRESS[0])), [(k, run.why(k)) for k in (S, PRESS[0])])
    for kw, members, use in ((S, [row("PART", 1, 0, 0, 0.5, 1.5)], PRESS), (S, [row("SEG", 1, 2, 3, 0), row("SEG", 5, 6, 7, 7)], PRESS), (N, [row("NODE", 1, 2, 3), row("DPART", 77), row("DNODE", 9999)], SPC)):
        rc, o, _ = run(TWO + CV + [kw, f10(11)] + members + use)
        check("%s 의 %s — 그대로 두고 말하지 않는다" % (kw, " · ".join(m.split()[0] for m in members)), run.cls(kw) == "exact" and o.of(kw) == [[f10(11)] + members], (o.of(kw), run.why(kw)))
    # 상자 — starter 는 읽지 못한 상자를 말없이 넘어간다(재 봄, 2026-12-28). 예전엔 없는 번호도 *DEFINE_BOX_LOCAL 의 번호도 `exact` 라 했다
    H, LSH = "*SET_SHELL_GENERAL", ["*DATABASE_HISTORY_SHELL_SET", f10(11)]
    sh = ["*SECTION_SHELL", f10(7, 2), f10(0.5), "*PART", "shell", f10(7, 7, 1), "*ELEMENT_SHELL", el(71, 7, 1, 2, 3, 4)]
    span = [-1.0, 9.0] * 3
    boxes = ["*DEFINE_BOX", f10(5, *span), "*DEFINE_BOX_LOCAL", f10(6, *span), f10(1.0, 0.0, 0.0, 0.0, 1.0, 0.0), f10(0.0, 0.0, 0.0)]
    for kw, tail, one, use in ((N, "", row("NODE", 1, 2), SPC), (H, "", row("ELEM", 71), LSH), (S, "_SHELL", row("SEG", 1, 2, 3, 4), PRESS)):
        go = lambda *members: run(TWO + sh + CV + boxes + [kw, f10(11)] + list(members) + use)[1]
        for name, members, no in (("없는 상자를 섞은 줄", [row("BOX" + tail, 5, 99)], "99"), ("없는 상자를 더하는 줄", [one, row("BOX" + tail, 98, 99)], "98, 99")):
            o = go(*members)
            check("★%s — %s: 그대로 두고 그 번호를 말한다" % (kw, name), run.cls(kw) == "approx" and "덱에 없는 상자(%s)" % no in run.why(kw) and o.of(kw) == [[f10(11)] + members], (o.of(kw), run.why(kw)))
        o = go(row("BOX" + tail, 99))
        check("★%s — 없는 상자뿐이면 세트와 그 세트에 건 카드를 뺀다" % kw, all(k not in o.keys() for k in (kw, use[0])) and run.cls(kw) == "dropped" and run.cls(use[0]) != "exact" and "비었다" in run.why(kw), [(k, run.cls(k), run.why(k)) for k in (kw, use[0])])
        for members in ([one, row("BOX" + tail, 6)], [row("ALL"), row("DBOX" + tail, 6)]):
            o = go(*members)
            check("★%s — %s 가 옮기지 않는 꼴의 상자를 쓴다" % (kw, members[1].split()[0]), run.cls(kw) == "approx" and "상자(6)" in run.why(kw) and "*DEFINE_BOX_LOCAL" in run.why(kw), run.why(kw))
        for members in ([row("BOX" + tail, 5)], [one, row("BOX" + tail, 5)], [row("ALL"), row("DBOX" + tail, 99)]) + (([row("BOX" + tail, 5, 0, 0, 99)],) if tail else ()):
            o = go(*members)
            check("%s — %s 는 그대로다" % (kw, " · ".join(" ".join(m.split()) for m in members)), run.cls(kw) == "exact" and o.of(kw) == [[f10(11)] + members], (o.of(kw), run.why(kw)))
    o = run(TWO + sh + CV + [S, f10(11), row("SHELL", 71, 999)] + PRESS)[1]
    check("★%s — SHELL 줄의 없는 셸을 말한다" % S, run.cls(S) == "approx" and "요소 1 개" in run.why(S) and PRESS[0] in o.keys(), run.why(S))
    o = run(TWO + ["*SET_NODE_LIST", f10(12), f10(1, 2), N, f10(11), row("SET_NODE", 12), row("PART", 77), row("BOX", 99)] + SPC)[1]
    check("★%s — 푼 목록으로 고쳐 적는 세트도 없는 파트와 상자를 말한다" % N, "*SET_NODE_LIST" in o.keys() and N not in o.keys() and run.cls(N) == "approx" and "파트 1 개" in run.why(N) and "상자(99)" in run.why(N), run.why(N))
    # 요소 세트의 ELEM — 그 세트의 종류에서 찾는다. 셸에서만 찾아 있는 솔리드 · 보 · 스프링을 「덱에 없다」 고 했다(2026-12-28 검토)
    more = ["*SECTION_BEAM", f10(6, 1, 1.0, 2, 0), f10(1.0, 1.0, 0.0, 0.0), "*PART", "beam", f10(6, 6, 1), "*ELEMENT_BEAM", el(61, 6, 1, 2, 4), el(62, 6, 2, 3, 4),
            "*SECTION_DISCRETE", f10(5, 0), f10(0, 0), "*MAT_SPRING_ELASTIC", f10(5, 100.0), "*PART", "spring", f10(5, 5, 5), "*ELEMENT_DISCRETE", el(51, 5, 1, 101), el(52, 5, 2, 102)]
    pulley = ["*ELEMENT_BEAM_PULLEY", f10(63, 61, 62, 1, 0.0, 0.0)]
    tidy = lambda o, kw: [[l.split() for l in b] for b in o.of(kw)]
    for kind, one, two, pid in (("SOLID", 1, 2, 2), ("BEAM", 61, 62, 6), ("DISCRETE", 51, 52, 5)):
        G, L_ = "*SET_%s_GENERAL" % kind, "*SET_" + kind
        go = lambda *members, x=(): run(TWO + more + sh + boxes + list(x) + [G, f10(11)] + list(members))[1]
        go(row("ELEM", one))
        check("%s — 덱에 있는 요소를 적은 줄을 덱 결함이라 하지 않는다" % G, "덱 결함" not in run.why(G) and "비었다" not in run.why(G), run.why(G))
        for name, members, want in (("ELEM", [row("ELEM", two, one)], [one, two]), ("PART", [row("PART", pid)], [two] if kind == "SOLID" else [one, two]), ("ALL 에서 뺀", [row("ALL"), row("DELEM", one, 999)], [two]),
                                    ("더하고 빼고 다시 더한", [row("ELEM", one, two), row("DPART", pid), row("ELEM", one)], [one])):
            o = go(*members)
            check("★%s — %s 세트를 푼 목록으로 적는다" % (G, name), run.cls(G) == "exact" and G not in o.keys() and tidy(o, L_) == [[["11"], [str(n) for n in want]]], (o.of(L_), run.why(G)))
        o = go(row("ELEM", one, 999))
        check("★%s — 없는 요소가 섞이면 있는 것만 적고 몇 개가 빠지는지 말한다" % G, run.cls(G) == "approx" and "요소 1 개" in run.why(G) and tidy(o, L_) == [[["11"], [str(one)]]], (o.of(L_), run.why(G)))
        for name, member in (("없는 요소", row("ELEM", 999)), ("다른 종류에만 있는 번호", row("ELEM", 71)), ("없는 파트", row("PART", 99))):
            o = go(member)
            check("★%s — %s뿐이면 덱 결함으로 말하고 뺀다" % (G, name), run.cls(G) == "dropped" and L_ not in o.keys() and "덱 결함" in run.why(G) and "비었다" in run.why(G), run.why(G))
        for name, members in (("상자", [row("ELEM", one), row("BOX", 5)]), ("다른 세트", [row("SET", 12)])):
            o = go(*members)
            check("%s — %s로 고르는 줄은 풀지 못했다고 말한다" % (G, name), run.cls(G) == "dropped" and L_ not in o.keys() and "풀지 못했다" in run.why(G) and "덱 결함" not in run.why(G), run.why(G))
        go(row("ELEM", 63), x=pulley)
        check("%s — 옮기지 못한 요소 카드가 있는 덱이면 못 찾은 요소를 덱에 없다고 단정하지 않는다" % G, run.cls(G) == "dropped" and "덱 결함" not in run.why(G), run.why(G))
    G, DEATH = "*SET_SOLID_GENERAL", "*DEFINE_ELEMENT_DEATH_SOLID_SET"
    for name, deck, member in (("두께 셸이 걸린 솔리드 세트", thick, row("PART", 9)), ("안전띠가 걸린 보 세트", belt, row("PART", 8))):
        kw = G if deck is thick else "*SET_BEAM_GENERAL"
        run(deck + [kw, f10(11), member])
        check("%s 는 풀지 않는다" % name, run.cls(kw) == "dropped" and "풀지 못했다" in run.why(kw) and "덱 결함" not in run.why(kw), run.why(kw))
    o = run(TWO + [G, f10(11), row("PART", 2), DEATH, f10(11, 0.5)])[1]
    check("★%s 로 거는 %s 가 남는다" % (G, DEATH), DEATH in o.keys() and run.cls(DEATH) == "exact" and tidy(o, "*SET_SOLID") == [[["11"], ["2"]]], (o.of(DEATH), run.why(DEATH)))
    o = run(TWO + sh + [H, f10(11), row("ALL"), row("DELEM", 71), row("ELEM", 71)])[1]
    check("★%s — 뺀 뒤에 다시 더하는 세트를 푼 목록으로 적는다" % H, run.cls(H) == "exact" and tidy(o, "*SET_SHELL_LIST") == [[["11"], ["71"]]], run.why(H))


def titles(run):
    """`_ID` 카드는 벌마다 ID 줄(번호 · 제목)이 온다(Vol_I 5-76 · 5-130 · 33-99 · 33-115). 둘째 벌의 제목이 &로 시작하면 자료의 줄로 읽어, 없는 변수를 쓴다며 블록을 통째로 뺐다."""
    print("Z 둘째 벌의 ID 줄")
    DECK = TWO + CV + ["*SET_NODE_LIST", f10(11), f10(1, 2), "*SET_NODE_LIST", f10(12), f10(3, 4), "*SET_SEGMENT", f10(13), f10(1, 2, 3, 4)]
    kinds = {"*BOUNDARY_SPC_SET_ID": (f10(11, 0, 1), f10(12, 0, 0, 1)), "*BOUNDARY_SPC_NODE_ID": (f10(5, 0, 1), f10(6, 0, 0, 1)), "*BOUNDARY_PRESCRIBED_MOTION_SET_ID": (f10(11, 1, 0, 3, 1.0), f10(12, 2, 0, 3, 1.0)),
             "*LOAD_SEGMENT_ID": (f10(3, 1.0, 0.0, 1, 2, 3, 4), f10(3, 2.0, 0.0, 5, 6, 7, 8)), "*LOAD_SEGMENT_SET_ID": (f10(13, 3, 1.0), f10(13, 3, 2.0)), "*CONSTRAINED_JOINT_SPHERICAL_ID": (f10(5, 101), f10(6, 102))}
    full = list(kinds)[:4]                             # 번호 뒤에 칸 하나뿐이면 카드로 서지 않는 것 — 정의가 있는 이름이어도 제목이다
    v = par(("I v", 7))
    for kw, (a, b) in kinds.items():
        if kw in full:
            rc, o, _ = run(DECK + v + [kw, f10(1) + "first", a, f10(2) + "&v", b])
            check("★%s — 둘째 벌의 제목이 정의가 있는 이름 하나여도 카드로 읽지 않는다" % kw, [first(o, kw)[i] for i in (0, 1, 3)] == [f10(1) + "first", a, b] and len(first(o, kw)) == 4 and run.cls(kw) in ("exact", "approx"), (o.of(kw), run.why(kw)))
        for title in ("bolt", "&bolt", "&bolt M8", "& bolt", "&rate of loading bolt A", "<bolt>"):
            rows = [f10(1) + "first", a, f10(2) + title, b]
            rc, o, _ = run(DECK + [kw] + rows)
            check("%s%s — 둘째 벌의 제목 「%s」: 글자 그대로 남긴다" % ("" if title == "bolt" else "★", kw, title), rc == 3 and o.of(kw) == [rows] and run.cls(kw) in ("exact", "approx") and "변수" not in run.why(kw), (rc, o and o.of(kw), run.why(kw)))
    SPC, PRE = "*BOUNDARY_SPC_SET_ID", "*LOAD_SEGMENT_SET_ID"
    # 여전히 변수인 것 — 카드의 칸 · ID 줄의 번호 칸 · 뒤에 카드가 없는 줄
    for name, kw, rows in (("둘째 벌의 카드 칸", SPC, [f10(1) + "a", f10(11, 0, 1), f10(2) + "b", f10(12, "&nope", 1)]), ("둘째 ID 줄의 번호 칸", SPC, [f10(1) + "a", f10(11, 0, 1), f10("&nope") + "b", f10(12, 0, 1)]),
                           ("마지막 줄", SPC, [f10(1) + "a", f10(11, 0, 1), f10(12, "&nope")]), ("ID 줄 하나에 카드 둘", PRE, [f10(1) + "a", f10(13, 3, 1.0), f10(13, "&nope", 1.0)])):
        rc, o, _ = run(DECK + [kw] + rows)
        check("%s에 적은 없는 변수는 그대로 변수다" % name, kw not in o.keys() and run.cls(kw) == "dropped" and "변수 &nope" in run.why(kw), (o.of(kw), run.why(kw)))
    rc, o, _ = run(DECK + v + [PRE, f10(1) + "a", f10(13, 3, 1.0), f10(13, "&v"), f10(13, 3, 2.0)])
    check("두 칸으로도 서는 카드(압력)에서 정의가 있는 이름은 카드의 칸이다", "변수 &v" not in run.why(PRE) and "곡선 7" in run.why(PRE), (o.of(PRE), run.why(PRE)))
    # ID 줄을 하나만 적은 블록 — 가운데 카드가 「세트 &없는변수」 뿐이면 제목으로 보아 그 하중을 말없이 뺐다(2026-12-26). 벌마다 ID 줄이면 앞 카드에 카드가 바로 이어지지 않는다
    for name, rows in (("넷째까지", [f10(13, 3, 1.0), f10(13, "&nope"), f10(13, 3, 2.0), f10(13, 3, 3.0)]), ("둘째 · 셋째가 이어지는", [f10(13, 3, 1.0), f10(13, 3, 2.0), f10(13, "&nope"), f10(13, 3, 3.0)])):
        rc, o, _ = run(DECK + [PRE, f10(1) + "a"] + rows)
        check("★ID 줄 하나 · %s 카드 — 값이 없는 변수의 카드를 제목으로 보지 않는다" % name, PRE not in o.keys() and "*LOAD_SEGMENT_SET" not in o.keys() and run.cls(PRE) == "dropped" and "변수 &nope" in run.why(PRE), (o.of(PRE), run.cls(PRE), run.why(PRE)))
    rows = ["1,first", "11,0,1", "2,&bolt", "12,0,0,1"]
    rc, o, _ = run(DECK + [SPC] + rows)
    check("★쉼표로 적은 카드에서도", len(first(o, SPC)) == 4 and "&bolt" in first(o, SPC)[2] and "변수" not in run.why(SPC), (o.of(SPC), run.why(SPC)))
    rc, o, _ = run(longer(DECK + [SPC, f10(1) + "first", f10(11, 0, 1), f10(2) + "&bolt", f10(12, 0, 0, 1)]), head="*KEYWORD LONG=Y")
    check("★LONG 덱에서도", len(first(o, SPC)) == 4 and "&bolt" in first(o, SPC)[2] and "변수" not in run.why(SPC), (o and o.of(SPC), run.why(SPC)))
    BD = "*BOUNDARY_SPC_SET_BIRTH_DEATH_ID"
    rows = [f10(1) + "a", f10(11, 0, 1), f10(0.0, 0.5), f10(2) + "&bolt", f10(12, 0, 0, 1), f10(0.1, 0.6)]
    rc, o, _ = run(DECK + [BD] + rows)
    check("★한 벌이 두 줄인 카드(BIRTH_DEATH) — 둘째 줄을 ID 줄로 읽지 않는다", "변수" not in run.why(BD) and "BIRTH 0. · DEATH 0.5" in run.why(BD) and "BIRTH 0.1 · DEATH 0.6" in run.why(BD), run.why(BD))


def number_titles(run):
    """둘째 벌부터의 ID 줄에 번호만 있거나 제목이 숫자 하나인 꼴(「2  200」)을 카드로 읽어, 없는 세트와 곡선을 가리킨다며 하중을 뺐다(2026-12-28)."""
    print("Z8 둘째 벌의 제목이 숫자 하나인 ID 줄")
    base = TWO + CV + ["*DEFINE_CURVE", f10(4)] + ["%20g%20g" % q for q in ((0, 1), (9, 1))]
    base += ["*SET_NODE_LIST", f10(11), f10(1, 2), "*SET_NODE_LIST", f10(12), f10(3, 4), "*SET_SEGMENT", f10(13), f10(1, 2, 3, 4), "*SET_SEGMENT", f10(14), f10(5, 6, 7, 8)]
    PRE = "*LOAD_SEGMENT_SET_ID"
    kinds = {PRE: (f10(13, 3, 1.0), f10(14, 4, 2.0)), "*LOAD_SEGMENT_ID": (f10(3, 1.0, 0.0, 1, 2, 3, 4), f10(4, 2.0, 0.0, 5, 6, 7, 8)), "*CONSTRAINED_NODE_SET_ID": (f10(11, 1), f10(12, 2)),
             "*BOUNDARY_SPC_SET_ID": (f10(11, 0, 1), f10(12, 0, 0, 1)), "*BOUNDARY_SPC_NODE_ID": (f10(5, 0, 1), f10(6, 0, 0, 1)), "*BOUNDARY_PRESCRIBED_MOTION_SET_ID": (f10(11, 1, 0, 3, 1.0), f10(12, 2, 0, 4, 1.0))}
    for kw, (a, b) in kinds.items():
        for name, x, y in (("번호만", f10(1), f10(2)), ("숫자 하나", f10(1, 100), f10(2, 200)), ("왼쪽에 붙인 숫자", f10(1) + "100", f10(2) + "200")):
            rc, o, _ = run(base + [kw, x, a, y, b])
            check("%s%s — 둘째 벌의 ID 줄이 %s: 두 벌을 그대로 남긴다" % ("" if name == "번호만" else "★", kw, name), rc == 3 and o.of(kw) == [[x, a, y, b]] and run.cls(kw) in ("exact", "approx") and "덱에 없다" not in run.why(kw), (o and o.of(kw), run.why(kw)))
    # 어느 쪽으로도 읽히는 줄 — 하나만 덱에 있으면 ID 줄로 읽되 그렇게 말하고, 다 있으면 전처럼 카드로 읽되 말한다
    rc, o, _ = run(base + [PRE, f10(1, 100), f10(13, 3, 1.0), f10(14, 200), f10(14, 4, 2.0)])
    check("★ID 줄의 번호가 있는 세트의 번호면 — 두 벌을 남기고 그렇게 읽었다고 말한다", len(first(o, PRE)) == 4 and run.cls(PRE) == "approx" and "「14 200」" in run.why(PRE) and "ID 줄(번호 · 제목)로 읽었다" in run.why(PRE), (o.of(PRE), run.why(PRE)))
    rc, o, _ = run(base + [PRE, f10(1, 100), f10(13, 3, 1.0), f10(14, 4), f10(14, 4, 2.0)])
    check("★번호와 제목이 둘 다 있는 것의 번호면 — 카드로 읽었다고 말한다", run.cls(PRE) == "approx" and "「14 4」" in run.why(PRE) and "카드로 읽었다" in run.why(PRE), (o.of(PRE), run.why(PRE)))
    # 진짜 덱 결함은 그대로 말한다 — ID 줄이 하나뿐인 블록 · 마지막 줄 · 다음 줄도 서지 않는 줄
    for name, rows in (("ID 줄 하나 · 카드 넷", [f10(13, 3, 1.0), f10(14, 4, 1.0), f10(13, 99), f10(14, 4, 2.0)]), ("마지막 줄", [f10(13, 3, 1.0), f10(13, 99)]), ("다음 줄도 없는 세트", [f10(13, 3, 1.0), f10(2, 200), f10(77, 4, 1.0)])):
        rc, o, _ = run(base + [PRE, f10(1) + "a"] + rows)
        check("없는 것을 가리키는 카드(%s)는 그대로 덱 결함으로 말한다" % name, run.cls(PRE) == "dropped" and "덱에 없다" in run.why(PRE), (o.of(PRE), run.cls(PRE), run.why(PRE)))


def stops(run):
    """starter 가 큰 소리로 멈추는데 우리가 먼저 말하지 않던 자리(모두 starter 로 재 봄, 2026-12-26)."""
    print("Z2 멈추는 것을 먼저 말하기")
    base = ["*NODE"] + NODES + SOLID + PART + SEC + END + ["*DEFINE_CURVE", f10(5)] + ["%20g%20g" % q for q in ((-0.5, -8), (0, 0), (1, 6))] + ["*DEFINE_CURVE", f10(6)] + ["%20g%20g" % q for q in ((0, 100), (1, 200))]
    steel = lambda kw, *c2: [kw, f10(1, "7.80E-09", 2.0e5, 0.3, 100.0, 0.0, 0.5), f10(*c2), f10(0.0), f10(0.0)]
    foam = lambda kw, *rows: [kw, f10(1, "1.0E-09", 1000.0, 0.0, 5.0)] + list(rows)
    one = f10(1.0, 1.0, 1.0, 5)
    cases = [("*MAT_MOONEY-RIVLIN_RUBBER", "LCID", lambda n: ["*MAT_MOONEY-RIVLIN_RUBBER", f10(1, "1.0E-09", 0.49), f10(1.0, 1.0, 1.0, 5 * n)]), ("*MAT_027", "LCID", lambda n: ["*MAT_027", f10(1, "1.0E-09", 0.49), f10(2.0, 1.0, 1.0, 5 * n)]),
             ("*MAT_SIMPLIFIED_RUBBER/FOAM", "LC/TBID", lambda n: foam("*MAT_SIMPLIFIED_RUBBER/FOAM", f10(1.0, 1.0, 1.0, 5 * n), f10(0.0))), ("*MAT_SIMPLIFIED_RUBBER/FOAM", "LCUNLD", lambda n: foam("*MAT_SIMPLIFIED_RUBBER/FOAM", one, f10(5 * n))),
             ("*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", "LC/TBID", lambda n: foam("*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", f10(1.0, 1.0, 1.0, 5 * n), f10(5))), ("*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", "LCUNLD", lambda n: foam("*MAT_SIMPLIFIED_RUBBER_WITH_DAMAGE", one, f10(5 * n))),
             ("*MAT_CRUSHABLE_FOAM", "LCID", lambda n: ["*MAT_CRUSHABLE_FOAM", f10(1, "1.0E-09", 10.0, 0.0, 6 * n, 1.0)])]
    cases += [(kw, "LCSS", lambda n, kw=kw: steel(kw, 0.0, 0.0, 6 * n)) for kw in ("*MAT_PIECEWISE_LINEAR_PLASTICITY", "*MAT_024", "*MAT_PIECEWISE_LINEAR_PLASTICITY_LOG_INTERPOLATION", "*MAT_MODIFIED_PIECEWISE_LINEAR_PLASTICITY", "*MAT_PLASTICITY_WITH_DAMAGE")]
    cases += [("*MAT_PLASTICITY_WITH_DAMAGE", "LCSR", lambda n: steel("*MAT_PLASTICITY_WITH_DAMAGE", 0.0, 0.0, 6, 6 * n))]
    cases += [("*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", "LC%d" % k, lambda n, k=k: ["*MAT_STRAIN_RATE_DEPENDENT_PLASTICITY", f10(1, "7.80E-09", 2.0e5, 0.3), f10(*[6, 1000.0] + [6 * n if i == k else 0 for i in (2, 3, 4)])]) for k in (2, 3, 4)]
    cases += [("*MAT_TABULATED_JOHNSON_COOK", "LCK1", lambda n: ["*MAT_TABULATED_JOHNSON_COOK", f10(1, "7.80E-09", 2.0e5, 0.3, 4.0e8, 300.0, 1.0), f10(6 * n, 0, 6)])]
    link = ["*ELEMENT_DISCRETE", el(9, 2, 1, 7), "*PART", "s", f10(2, 2, 2), "*SECTION_DISCRETE", f10(2, 0), f10(0.0)] + MAT
    cases += [("*MAT_SPRING_NONLINEAR_ELASTIC", "LCD", lambda n: link + ["*MAT_SPRING_NONLINEAR_ELASTIC", f10(2, 5 * n)]), ("*MAT_SPRING_NONLINEAR_ELASTIC", "LCR", lambda n: link + ["*MAT_SPRING_NONLINEAR_ELASTIC", f10(2, 5, 6 * n)]),
              ("*MAT_DAMPER_NONLINEAR_VISCOUS", "LCDR", lambda n: link + ["*MAT_DAMPER_NONLINEAR_VISCOUS", f10(2, 5 * n)])]
    for kw, cell, card in cases:
        for n in (-1, 1):
            rc, o, _ = run(base + card(n))
            said = "덱 결함 — %s 에 음수(-" % cell in run.why(kw)
            check("★%s 의 %s 가 음수면 starter 가 멈춘다고 먼저 말한다" % (kw, cell) if n < 0 else "%s 의 %s 가 양수면 말하지 않는다" % (kw, cell), rc == 3 and said == (n < 0) and (n > 0 or run.cls(kw) == "dropped"), (rc, run.cls(kw), run.why(kw)))
    rc, o, _ = run(base + steel("*MAT_PIECEWISE_LINEAR_PLASTICITY", 0.0, 0.0, 6, -6))
    check("024 의 음수 LCSR 은 매뉴얼에 뜻이 있다(이분 탐색) — 덱 결함이라 하지 않는다", "음수" not in run.why("*MAT_PIECEWISE_LINEAR_PLASTICITY"), run.why("*MAT_PIECEWISE_LINEAR_PLASTICITY"))
    # 덱에 없는 번호만 든 세트 — 아무 데도 걸리지 않고, 절점 하중이면 멈춘다(오류 3026)
    DECK = TWO + CV + ["*SET_NODE_LIST", f10(11), f10(901, 902), "*SET_NODE_LIST", f10(12), f10(1, 902), "*SET_PART_LIST", f10(21), f10(98, 99), "*SET_PART_LIST", f10(22), f10(1, 99)]
    for kw, card, more, what in (("*LOAD_NODE_SET", lambda i: f10(i, 3, 3, 1.0), [], "절점이"), ("*BOUNDARY_SPC_SET", lambda i: f10(i, 0, 1, 1, 1), [], "절점이"), ("*BOUNDARY_PRESCRIBED_MOTION_SET", lambda i: f10(i, 3, 0, 3, 1.0), [], "절점이"), ("*INITIAL_VELOCITY", lambda i: f10(i), [f10(0.0, 0.0, -1.0)], "절점이"),
                                 ("*INITIAL_VELOCITY_GENERATION", lambda i: f10(i + 10, 1, 0.0, 0.0, 0.0, -1.0), [f10(0.0)], "파트가"), ("*CONTACT_AUTOMATIC_SINGLE_SURFACE", lambda i: f10(i + 10, 0, 2), [f10(0.1), f10(0.0)], "파트가")):
        for i in (11, 12):
            rc, o, _ = run(DECK + [kw, card(i)] + more)
            gone = i == 11
            check("%s%s — %s" % ("★" if gone else "", kw, "덱에 없는 번호만 든 세트면 빼고 말한다" if gone else "하나라도 있으면 그대로다"), (kw in o.keys()) != gone and ("%s 하나도 덱에 없다" % what in run.why(kw)) == gone, (o.keys(), run.why(kw)))
    for name, kw, rows in (("접촉에서 뺄 파트", "*CONTACT_AUTOMATIC_SINGLE_SURFACE", [f10(21, 0, 6), f10(0.1), f10(0.0)]), ("초기 속도에서 뺄 절점", "*INITIAL_VELOCITY", [f10(12, 11), f10(0.0, 0.0, -1.0), f10(0.0)]), ("벽에서 뺄 절점", "*RIGIDWALL_PLANAR", [f10(12, 11), f10(0.0, 0.0, -1.0, 0.0, 0.0, 1.0)])):
        rc, o, _ = run(DECK + [kw] + rows)
        check("%s의 세트는 빠진 번호뿐이어도 카드를 남긴다(뺄 것이 없을 뿐이다)" % name, kw in o.keys() and "하나도 덱에 없다" not in run.why(kw), (o.keys(), run.why(kw)))


def layers(run):
    """층마다의 재질 각(ICOMP 1) — starter 는 두께 셸에서만 읽고, LONG 카드면 한 줄에서 넷만 읽는다(starter 안쪽 값으로 재 봄, 2026-12-26)."""
    print("Z3 층마다의 각")
    more = [node(i + 201, c[0] + 5, c[1], c[2]) for i, c in enumerate(CUBE)]
    ortho = ["*MAT_ORTHOTROPIC_ELASTIC", f10(9, "1.5E-09", 130000.0, 9000.0, 9000.0, 0.02, 0.02, 0.3), f10(5000.0, 5000.0, 3000.0, 0.0, 0.0), f10(0.0, 0.0, 0.0, 1.0, 0.0, 0.0), f10(0.0, 0.0, 0.0, 0.0, 1.0, 0.0)]
    angle = lambda s, n: ["%g" % (10 * s + k) for k in range(n)]
    def deck(kw, layers_, mat=ortho, icomp=1, turn=angle, title=False):
        thick = kw == "*SECTION_TSHELL"
        els = ["*ELEMENT_TSHELL", el(21, 5, *range(1, 9)), el(22, 6, *range(201, 209))] if thick else ["*ELEMENT_SHELL", el(21, 5, 1, 2, 3, 4), el(22, 6, 201, 202, 203, 204)]
        sec = [kw + "_TITLE" * title]
        for s, n in enumerate(layers_, 5):
            a = turn(s, n)
            sec += ["sec %d" % s] * title + [f10(s, 1 if thick else 2, 1.0, n, 0, 0, icomp)] + ([] if thick else [f10(1.0, 1.0, 1.0, 1.0)]) + ([f10(*a[i:i + 8]) for i in range(0, n, 8)] if icomp else [])
        return ["*NODE"] + NODES + more + els + ["*PART", "p", f10(5, 5, 9), "*PART", "q", f10(6, 5 + (len(layers_) > 1), 9)] + sec + mat + END
    def got(o, kw, title=False):
        """낸 섹션 카드의 줄들 — 표준 폭 표지(-)와 칸"""
        head = [l for l in o.raw.split("\n") if l.startswith(kw)]
        return head, [[x for x in cells(l) if x] for l in first(o, kw + "_TITLE" * title)]
    T, S = "*SECTION_TSHELL", "*SECTION_SHELL"
    for title in (False, True):
        rc, o, _ = run(longer(deck(T, (5, 9), title=title)), head="*KEYWORD LONG=Y")
        head, rows = got(o, T, title)
        check("★LONG 덱의 두께 셸 — 층의 각이 넷을 넘으면 그 카드를 표준 폭(` -`)으로 적는다%s" % (" · 제목마다" if title else ""), len(head) == 1 and head[0].split()[1:] == ["-"] and [r for r in rows if len(r) == 8][-1:] == [["%d" % (60 + k) for k in range(8)]] and rows[-1] == ["68"] and "표준 폭" in run.why(T + "_TITLE" * title), (head, rows, run.why(T + "_TITLE" * title)))
    rc, o, _ = run(longer(deck(T, (4,))), head="*KEYWORD LONG=Y")
    check("층이 넷이면 LONG 그대로다(제대로 읽힌다)", got(o, T)[0] == [T] and "표준 폭" not in run.why(T), (got(o, T), run.why(T)))
    rc, o, _ = run(deck(T, (5, 9)))
    check("표준 폭 덱은 그대로다 · 두께 셸의 각은 읽힌다", got(o, T)[0] == [T] and "표준 폭" not in run.why(T) and "재질 각" not in run.why(T), (got(o, T)[0], run.why(T)))
    rc, o, _ = run(longer(deck(S, (9, 9))), head="*KEYWORD LONG=Y")
    check("★LONG 덱에 겹쳐 적은 셸 섹션 — 그대로면 다음 섹션을 찾지 못하고 멈춘다(오류 178)", got(o, S)[0] == [S + " -"] and "오류 178" in run.why(S), (got(o, S), run.why(S)))
    rc, o, _ = run(longer(deck(S, (9,))), head="*KEYWORD LONG=Y")
    check("셸 섹션이 하나면 폭을 바꾸지 않는다", got(o, S)[0] == [S], got(o, S)[0])
    for name, k, want in (("방향이 있는 재질이면 모든 층의 각이 0 이 된다고 말한다", {}, True), ("각이 모두 0 이면 말할 것이 없다", {"turn": lambda s, n: ["0"] * n}, False), ("방향이 없는 재질이면 각에 뜻이 없다", {"mat": ["*MAT_ELASTIC", f10(9, 7.85e-9, 2.1e5, 0.3)]}, False), ("ICOMP 가 0 이면 각의 줄이 없다", {"icomp": 0}, False)):
        rc, o, _ = run(deck(S, (3,), **k))
        check("%s셸의 층 각 — %s" % ("★" if want else "", name), ("재질 각" in run.why(S)) == want and (run.cls(S) == "dropped") == want and (not want or "50 · 51 · 52" in run.why(S)), (run.cls(S), run.why(S)))
    # 보 요소 식
    bar = lambda form: ["*ELEMENT_BEAM", el(9, 3, 1, 2, 3), "*PART", "bar", f10(3, 3, 1), "*SECTION_BEAM", f10(3, form, 1.0, 2, 0), f10(1.0, 1.0, 1.0, 1.0), f10(0.0)]
    B_ = "*SECTION_BEAM"
    for form in (5, 7, 8, 10, 11, 12, 13, 14, 1, 4):
        rc, o, _ = run(BASE + bar(form))
        bad = form not in (1, 4)
        check("%sELFORM %d 인 보 — %s" % ("★" if bad else "", form, "starter 가 멈춘다고 먼저 말한다" if bad else "받는다"), ("받지 않는 보 요소 식" in run.why(B_)) == bad and (run.cls(B_) == "dropped") == bad, (run.cls(B_), run.why(B_)))


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = tempfile.mkdtemp(prefix="koorm_export_or_")
    try:
        run = Run(os.path.abspath(sys.argv[1]), root)
        for f in (mesh, curve, scales, rigid, contact, parts, laminate, substitutes, viscous, loads, refs, forms, variables, undefined, pointers, lost, unread, named, numbers, scoped, options, received, blanks, rubbers, remarks, named_away, beam_cards, marks, stacked, commas, frictions, particles, erosion, members, titles, number_titles, stops, layers, spot_welds, weld_nodes, wall_nodes, speeds, ledger):
            f(run)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print("\n%d OK · %d FAIL" % (len(OKS), len(FAILS)))
    for f in FAILS:
        print("  FAIL " + f)
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
