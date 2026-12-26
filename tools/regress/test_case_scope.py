#!/usr/bin/env python3
# 케이스(*CASE)마다 따로 읽히는 정의를 「같은 번호를 두 번 정의했다」 로 세지 않는지, 진짜 겹침은 그대로 잡는지 재는 회귀 시험
"""**케이스마다 한 벌인 정의** (2026-12-26 · 미룬 결함 [83]).

왜 이 시험이 있나 — `*CASE_BEGIN_1` 과 `*CASE_BEGIN_2` 안에 같은 번호의 파트를 하나씩 적은 덱은 케이스마다 한 벌만 읽힌다(Vol_I 7-1 ~ 7-4). 그것을 겹침으로 세어
`info --strict` 가 rc 1 이고 modelmeta 의 `duplicate_parts` 에 그 번호가 들었다. 재질 · 섹션 · 세트 · 절점 · 요소도 같았다.

무엇을 보나
  C-1 ★여섯 종류를 두 부분 케이스에 하나씩 — --strict rc 0 · duplicate_parts 빈 목록 · modelmeta 는 어느 정의로 셌는지 말한다
  C-2 ★함께 읽히는 겹침은 그대로 — 케이스 밖과 안 · 한 부분 케이스에 둘 · 한 `*CASE` 가 두 부분 케이스를 함께 고른다 · 걸친 구간
  C-3 `*CASE` 가 부분 케이스를 하나씩 고르면 겹침이 아니다(고정 칸 · 쉼표 · LONG=Y · 명령줄 카드가 낀 것)
  C-4 키워드 줄 끝의 `CID = n` 도 부분 케이스다 — `*CASE` 가 있을 때만(Remark 2)
  C-5 ★인클루드 — `*CASE_BEGIN_n` 안의 `*INCLUDE` 가 끌어온 카드는 그 부분 케이스다(두 겹 인클루드도)
  C-6 케이스가 없는 덱은 예전 그대로 겹침이다 · `*SET_…` 의 종류에 줄 끝의 글이 섞이지 않는다

usage: test_case_scope.py <KooRemapper 바이너리>
"""
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
FAILS, N = [], [0]


def check(name, cond, detail=""):
    N[0] += 1
    print("  %-110s %s" % (name, "OK" if cond else "FAIL"))
    if not cond:
        FAILS.append("%s   %s" % (name, str(detail).strip()[:700]))


def ints(*v, w=10):
    return "".join("%*s" % (w, x) for x in v)


def node(n, x, y, z, w=8, r=16):
    return "%*d" % (w, n) + "".join("%*.4f" % (r, q) for q in (x, y, z))


CUBE = [(x, y, z) for z in (0, 1) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
TWO = "겹칩니다"


def deck(body, w=8, head="*KEYWORD", skip=""):
    """육면체 하나(절점 1 ~ 8 · 요소 1 · PID 1 · SECID 1 · MID 1). PART · SECTION · MAT 은 body 에 없는 것만 채운다(skip 은 인클루드에 있는 것)"""
    c, r = max(w, 10), 20 if w == 20 else 16
    base = {"*PART": "*PART\nbase\n%s\n" % ints(1, 1, 1, w=c), "*SECTION": "*SECTION_SOLID\n%s\n" % ints(1, 1, w=c), "*MAT": "*MAT_ELASTIC\n%s\n" % ints(1, "7.85E-9", "210000.", "0.3", w=c)}
    return "%s\n*NODE\n%s\n*ELEMENT_SOLID\n%s\n%s%s*END\n" % (head, "\n".join(node(i + 1, *p, w=w, r=r) for i, p in enumerate(CUBE)), ints(1, 1, *range(1, 9), w=w), body,
                                                            "".join(t for k, t in base.items() if k != skip and not any(l.startswith(k) for l in body.splitlines())))


part = lambda title, pid=1, w=10: "*PART\n%s\n%s\n" % (title, ints(pid, 1, 1, w=w))
inside = lambda n, text: "*CASE_BEGIN_%d\n%s*CASE_END_%d\n" % (n, text, n)
CASE = lambda cid, subs, w=10: "*CASE\n%s\n%s\n" % (ints(cid, w=w), ints(*subs, w=w))
KINDS = {"파트": lambda k: part("p%d" % k), "섹션": lambda k: "*SECTION_SOLID\n%s\n" % ints(1, k), "재질": lambda k: "*MAT_ELASTIC\n%s\n" % ints(1, "7.85E-9", "%d.0E5" % k, "0.3"),
         "세트": lambda k: "*SET_NODE_LIST\n%s\n%s\n" % (ints(5), ints(k, k + 1)), "절점": lambda k: "*NODE\n%s\n" % node(50, 0.5, 0.5, 0.1 * k),
         "요소": lambda k: "*ELEMENT_SOLID\n%s\n" % ints(7, 1, *(range(1, 9) if k == 1 else (2, 3, 4, 1, 6, 7, 8, 5)), w=8)}


def main():
    if len(sys.argv) < 2:
        print(__doc__.strip().splitlines()[-1])
        return 2
    b = os.path.abspath(sys.argv[1])
    d = tempfile.mkdtemp(prefix="case_")

    def go(text, **files):
        """(--strict rc, info 글, duplicate_parts, modelmeta 글)"""
        for f in glob.glob(os.path.join(d, "*")):
            os.remove(f)
        for n, t in dict({"m.k": text, "c.yaml": "model: m.k\ndetect: false\n"}, **{k + ".k": v for k, v in files.items()}).items():
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        call = lambda *a: subprocess.run([b, *a], capture_output=True, text=True, timeout=300, cwd=d, encoding="utf-8", errors="replace")
        p, q = call("info", "m.k", "--strict"), call("modelmeta", "c.yaml")
        j = glob.glob(os.path.join(d, "*_modelmeta.json"))
        return p.returncode, p.stdout + p.stderr, json.load(open(j[0], encoding="utf-8"))["model"].get("duplicate_parts") if j else None, q.stdout + q.stderr

    apart = lambda r: r[0] == 0 and TWO not in r[1] and r[2] == []
    twice = lambda r, pids=(1,): r[0] == 1 and TWO in r[1] and r[2] == list(pids)
    brief = lambda r: (r[0], [l for l in r[1].splitlines() if TWO in l or "ERROR" in l][:3], r[2])
    try:
        for name, card in KINDS.items():
            r = go(deck(inside(1, card(1)) + inside(2, card(2))))
            check("C-1 ★%s — 두 부분 케이스에 하나씩이면 겹침이 아니다" % name, apart(r), brief(r))
            r = go(deck(card(1) + inside(2, card(2))))
            check("C-2 ★%s — 케이스 밖의 것은 모든 케이스에서 읽힌다(밖 + 안은 겹침)" % name, r[0] == 1 and TWO in r[1] and r[2] == ([1] if name == "파트" else []), brief(r))
        r = go(deck(inside(1, part("one")) + inside(2, part("two"))))
        check("C-1 modelmeta 가 말한다 — 어느 정의로 셌나 · 그 PID", "케이스" in r[3] and "PID 1" in r[3], r[3][-400:])
        r = go(deck(part("one")))
        check("C-1 케이스가 없으면 그 말이 없다", "케이스" not in r[3], r[3][-400:])
        both = inside(1, part("one")) + inside(2, part("two"))
        for name, text in (("한 부분 케이스에 둘", inside(1, part("one") + part("two"))), ("같은 부분 케이스를 두 번 열었다", inside(1, part("one")) + inside(1, part("two"))),
                           ("한 `*CASE` 가 둘을 함께 고른다", CASE(1, (1, 2)) + both), ("두 `*CASE` 가운데 하나가 둘을 함께", CASE(1, (1,)) + CASE(2, (1, 2)) + both),
                           ("걸친 구간의 가운데", "*CASE_BEGIN_1\n*CASE_BEGIN_2\n%s*CASE_END_1\n%s*CASE_END_2\n" % (part("one"), part("two")))):
            r = go(deck(text))
            check("C-2 ★%s — 겹침" % name, twice(r), brief(r))
        r = go(deck(inside(1, part("one") + part("nine", 9)) + inside(2, part("two") + part("nine", 9)) + inside(2, part("again"))))
        check("C-2 세 번 — 함께 읽히는 앞 정의와 견준다(첫 정의가 다른 케이스여도 잡는다)", twice(r), brief(r))

        cards = "*CASE\n%s\nmemory=%s\nncpu=4\n%s\n"
        for name, text, kw in (("고정 칸", CASE(1, (1,)) + CASE(2, (2,)) + both, {}), ("쉼표", "*CASE\n1,first\n1\n*CASE\n2,second\n2,\n" + both, {}),
                               ("명령줄 카드가 낀 것", cards % (ints(1, "job1"), "100m", ints(1)) + cards % (ints(2, "job2"), "200m", ints(2)) + both, {}),
                               ("고르지 않은 부분 케이스 3 의 것은 읽히지 않는다", CASE(1, (1,)) + part("one") + inside(3, part("three") + part("four")), {}),
                               ("LONG=Y 덱", CASE(1, (1,), 20) + CASE(2, (2,), 20) + inside(1, part("one", w=20)) + inside(2, part("two", w=20)), {"w": 20, "head": "*KEYWORD LONG=Y"})):
            r = go(deck(text, **kw))
            check("C-3 ★`*CASE` 가 하나씩 고른다 — %s" % name, apart(r), brief(r))

        tag = "*PART CID = %d\n%s\n" % (1, "one\n" + ints(1, 1, 1)) + "*PART   cid=2\n%s\n" % ("two\n" + ints(1, 1, 1))
        r = go(deck(CASE(1, (1,)) + CASE(2, (2,)) + tag))
        check("C-4 ★키워드 줄 끝의 `CID = n` — `*CASE` 가 있으면 부분 케이스다", apart(r), brief(r))
        r = go(deck(tag))
        check("C-4 `*CASE` 가 없는 덱의 `CID = n` 은 보지 않는다(겹침)", twice(r), brief(r))
        r = go(deck(CASE(1, (1,)) + CASE(2, (2,)) + "*SET_NODE_LIST CID = 1\n%s\n%s\n*SET_NODE_LIST CID = 1\n%s\n%s\n" % ((ints(5), ints(1, 2)) * 2)))
        check("C-6 `CID = 1` 을 단 세트 둘은 겹침이다(종류에 줄 끝의 글이 섞이지 않는다)", r[0] == 1 and "SID 5" in r[1], brief(r))

        inc = lambda n, f: inside(n, "*INCLUDE\n%s\n" % f)
        one, two = "*KEYWORD\n%s*END\n" % part("one"), "*KEYWORD\n%s*END\n" % part("two")
        r = go(deck(inc(1, "a.k") + inc(2, "b.k"), skip="*PART"), a=one, b=two)
        check("C-5 ★두 부분 케이스가 파일을 하나씩 끌어온다", apart(r), brief(r))
        r = go(deck(inc(1, "a.k") + inside(2, part("two"))), a=one)
        check("C-5 ★하나는 파일 · 하나는 주 덱에", apart(r), brief(r))
        r = go(deck(inc(1, "a.k") + inc(2, "b.k"), skip="*PART"), a="*KEYWORD\n*INCLUDE\nc.k\n*END\n", b=two, c=one)
        check("C-5 ★끌어온 파일이 다시 끌어온 파일도", apart(r), brief(r))
        r = go(deck("*INCLUDE\na.k\n" + inside(2, part("two"))), a=one)
        check("C-5 케이스 밖에서 끌어온 파일은 모든 케이스에서 읽힌다(겹침)", twice(r), brief(r))
        r = go(deck(inside(1, "*INCLUDE\na.k\n" + part("two"))), a=one)
        check("C-5 한 부분 케이스에 파일과 주 덱(겹침)", twice(r), brief(r))

        r = go(deck(part("one") + part("two")))
        check("C-6 케이스가 없는 덱의 겹침은 예전 그대로", twice(r), brief(r))
    finally:
        shutil.rmtree(d, ignore_errors=True)

    print("\n%s — %d 항" % ("ALL PASS" if not FAILS else "FAIL %d" % len(FAILS), N[0]))
    for f in FAILS:
        print("  - " + f.replace("\n", " ⏎ "))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
