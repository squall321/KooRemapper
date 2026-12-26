#!/usr/bin/env python3
# contact detect 시험들이 같이 쓰는 도우미 — 네 판을 쌓은 덱에 접촉 동작을 단독 · assemble 로 돌리고 산출의 접촉 쌍을 읽는다
import os
import shutil
import subprocess
import tempfile

from test_contact_detect_exclude import blocks, deck, ends, long_deck, pairs  # noqa: F401  (덱 · 읽개는 그 시험의 것 하나다)

DETECT = ("action: detect", "auto_create: true", "contact_type: auto", "tolerance: 0.01")


class Runs:
    """임시 폴더 하나와 점검 목록 — run(동작들, assemble 인가, 덱) → (rc, 산출 글, 화면 글)"""

    def __init__(self, binary, name):
        self.b, self.d, self.fails, self.n = os.path.abspath(binary), tempfile.mkdtemp(prefix=name + "_"), [], 0

    def check(self, name, cond, detail=""):
        self.n += 1
        print("  %-118s %s" % (name, "OK" if cond else "FAIL"))
        if not cond:
            self.fails.append("%s   %s" % (name, str(detail).strip()[-700:]))

    def yaml(self, actions, asm, ops=None):
        """actions — 동작마다 글 줄들. ops 이면 동작을 저마다 제 contact op 에 담는다(assemble)"""
        item = lambda a, ind: ["%s%s%s" % (ind, "  " if i else "- ", l) for i, l in enumerate(a)]
        if not asm:
            return "\n".join(["model: m.k", "output: o.k", "contacts:"] + [l for a in actions for l in item(a, "  ")]) + "\n"
        groups = [[a] for a in actions] if ops else [actions]
        return "\n".join(["base_model: m.k", "output: o", "operations:"] + [l for g in groups for l in ["  - type: contact", "    actions:"] + [x for a in g for x in item(a, "      ")]]) + "\n"

    def run(self, actions, asm=False, body=None, files=None, ops=False):
        for f in os.listdir(self.d):
            os.remove(os.path.join(self.d, f))
        for name, text in dict(files or {}, **{"m.k": body or deck(), "c.yaml": self.yaml(actions, asm, ops)}).items():
            with open(os.path.join(self.d, name), "w", encoding="utf-8") as f:
                f.write(text)
        r = subprocess.run([self.b, "assemble" if asm else "contact", "c.yaml"], cwd=self.d, capture_output=True, text=True, timeout=300, encoding="utf-8", errors="replace")
        p = os.path.join(self.d, "o.k")
        return r.returncode, open(p, encoding="utf-8", errors="replace").read() if os.path.exists(p) else None, r.stdout + r.stderr

    def both(self, *a, **k):
        """같은 동작을 단독 · assemble 로"""
        return self.run(*a, **k), self.run(*a, asm=True, **k)

    def done(self):
        shutil.rmtree(self.d, ignore_errors=True)
        print("\n%s — %d 항" % ("ALL PASS" if not self.fails else "FAIL %d" % len(self.fails), self.n))
        for f in self.fails:
            print("  - " + f.replace("\n", " ⏎ "))
        return 1 if self.fails else 0


def detect(*keys):
    return list(DETECT) + list(keys)


def contacts(text, w=10):
    """산출의 접촉마다 (제목, 두 쪽) — 세그먼트 세트로 건 쪽은 면(절점 묶음)들, 그 밖은 (SURFATYP, 번호)"""
    B, S, out = blocks(text), {}, []
    for k, d in B:
        if k.startswith("*SET_SEGMENT"):
            S[int(d[0][:w])] = frozenset(frozenset(int(v) for v in l.split()[:4]) for l in d[1:])
    heads = [l.split()[0] for l in text.split("\n") if l.startswith("*")]
    titles = [next((x[w:].strip() for x in text.split("\n")[i + 1:] if x[:1] != "$"), "") for i, l in enumerate(text.split("\n")) if l.startswith("*")]
    for (k, d), kw, title in zip(B, heads, titles):
        if k.startswith("*CONTACT_"):
            i, j, si, sj = (int(d[0][c * w:c * w + w].strip() or 0) for c in range(4))
            out.append((title if kw.endswith("_ID") else "", tuple(S[n] if t == 0 and n in S else (t, n) for n, t in ((i, si), (j, sj)))))
    return out


def made(text, w=10):
    """산출의 접촉 가운데 detect 가 만든 것(두 쪽이 세그먼트 세트이고 제목이 old 가 아니다)의 파트 쌍 — deck() 은 파트마다 절점 18 개를 차례로 갖는다"""
    who = lambda side: tuple(sorted({(n - 1) // 18 + 1 for q in side for n in q}))
    return sorted(tuple(sorted(who(x) for x in sides)) for title, sides in contacts(text or "", w) if title != "old" and all(isinstance(x, frozenset) for x in sides))


def lines_of(log, *words):
    """그 낱말이 다 든 줄 — `[contact]` 부터(시각 · 꼬리표는 뗀다)"""
    return [l[l.index("[contact]"):] for l in log.splitlines() if "[contact]" in l and all(w in l for w in words)]
