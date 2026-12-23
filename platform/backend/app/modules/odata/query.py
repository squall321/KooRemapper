# OData 질의 옵션($filter · $select · $orderby · $top · $skip · $count · $skiptoken)을 SQLite 문장으로 옮긴다 — 칸 이름은 표가 정한 것만, 값은 모두 묶음 인자로
"""설계 docs/02-design/features/deck-odata-1222.design.md §4.

- 문장에 글자로 들어가는 것은 `edm.py` 의 칸 이름과 여기 적힌 SQL 조각뿐이다. 받은 값은 어디서나 `?` 로 묶는다.
- 못 하는 문법은 틀린 답 대신 501(규격 9.3.1), 문법 · 꼴이 틀리면 400.
- null 은 규격대로 — `eq` · `ne` 는 null 도 값처럼 견주고(null eq null 참), `gt` · `lt` 는 한쪽이 null 이면 거짓이다(그래서 `not (a gt 1)` 은 null 줄도
  고른다). 함수는 null 이면 null 이고 null 인 줄은 고르지 않는다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.modules.odata.edm import BOOL, FILTER_FUNCTIONS, STR, EntitySet

MAX_TEXT = 4000                 # $filter 글자 수 — Power Query 는 주소를 2,048 자로 자른다(MaxUriLength 기본)
MAX_DEPTH = 40
MAX_ORDER = 10
_INT64 = 2 ** 63


class ODataError(Exception):
    """규격 꼴의 오류 — HTTP 상태 · 코드 낱말 · 사람에게 보일 글."""

    def __init__(self, status: int, code: str, message: str, retry_after: int | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.retry_after = status, code, message, retry_after


def bad(message: str) -> ODataError:
    return ODataError(400, "BadRequest", message)


def unsupported(message: str) -> ODataError:
    return ODataError(501, "NotImplemented", message)


@dataclass
class Query:
    where: str = "1"
    params: list = field(default_factory=list)
    select: list[str] | None = None          # None = 모두
    order: list[tuple[str, bool]] = field(default_factory=list)      # (칸, 내림차순)
    top: int | None = None
    skip: int = 0
    count: bool = False
    skiptoken: str | None = None


_SYSTEM = {"$filter", "$select", "$orderby", "$top", "$skip", "$count", "$skiptoken", "$format"}
_KNOWN = _SYSTEM | {"$expand", "$search", "$apply", "$compute", "$index", "$schemaversion", "$levels", "$deltatoken", "$id"}


def parse(items: list[tuple[str, str]], es: EntitySet, *, allow: frozenset[str] = frozenset(_SYSTEM)) -> Query:
    """주소의 질의 쌍 → Query. `$` 없는 시스템 옵션 이름은 거절한다(말없이 넘기면 거르지 않은 줄 전체가 간다)."""
    got: dict[str, str] = {}
    for k, v in items:
        if not k.startswith("$"):
            if f"${k}".lower() in _KNOWN:
                raise bad(f"질의 옵션은 달러 표시로 시작합니다 — ${k} 로 쓰십시오.")
            if k.startswith("@"):
                raise unsupported("매개변수 별칭(@…)은 받지 않습니다 — 값을 바로 적으십시오.")
            continue
        if k in got:
            raise bad(f"{k} 가 두 번 왔습니다.")
        if k not in _KNOWN:
            raise bad(f"모르는 질의 옵션입니다 — {k}")
        if k not in allow:
            raise unsupported(f"{k} 는 받지 않습니다.")
        got[k] = v
    q = Query()
    if "$filter" in got:
        q.where, q.params = compile_filter(got["$filter"], es)
    if "$select" in got:
        q.select = _select(got["$select"], es)
    if "$orderby" in got:
        q.order = _orderby(got["$orderby"], es)
    if "$top" in got:
        q.top = _whole("$top", got["$top"])
    q.skip = _whole("$skip", got["$skip"]) if "$skip" in got else 0
    if "$count" in got:
        if got["$count"] not in ("true", "false"):
            raise bad("$count 는 true 또는 false 입니다.")
        q.count = got["$count"] == "true"
    q.skiptoken = got.get("$skiptoken")
    return q


def _whole(name: str, v: str) -> int:
    if not re.fullmatch(r"\d{1,18}", v.strip(), re.ASCII):
        raise bad(f"{name} 는 0 이상의 정수입니다.")
    return int(v)


def _column(name: str, es: EntitySet) -> str:
    if name in es.by_name:
        return name
    if "/" in name or name[:1] in ("$", "@"):
        raise unsupported(f"경로 {name[:60]} 는 받지 않습니다 — 이 표의 칸만 됩니다.")
    raise bad(f"{es.name} 에 {name[:60]} 칸이 없습니다.")


def _select(text: str, es: EntitySet) -> list[str] | None:
    names = [n.strip() for n in text.split(",")]
    if "*" in names:
        return None
    return list(dict.fromkeys(_column(n, es) for n in names))


def _orderby(text: str, es: EntitySet) -> list[tuple[str, bool]]:
    out = []
    for item in text.split(","):
        m = re.fullmatch(r"\s*(\S+)(?:\s+(asc|desc))?\s*", item)
        if m is None:
            raise bad("$orderby 는 「칸 asc」 · 「칸 desc」 를 쉼표로 잇습니다.")
        if "(" in m[1]:
            raise unsupported("$orderby 에는 칸 이름만 됩니다.")
        out.append((_column(m[1], es), m[2] == "desc"))
        if es.big and out[-1][0] != es.key:
            raise unsupported(f"{es.name} 은 큰 표라 {es.key} 차례로만 냅니다 — $filter 로 좁혀 받은 뒤 늘어놓으십시오.")
    if len(out) > MAX_ORDER:
        raise bad(f"$orderby 는 칸 {MAX_ORDER}개까지입니다.")
    return out


# ── $filter ──────────────────────────────────────────────────────────────────
_TOKEN = re.compile(r"""\s*(?:(?P<str>'(?:[^']|'')*')|(?P<num>[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?![\w.])|(?P<id>[A-Za-z_$@][\w$]*(?:/[\w$]+)*)|(?P<op>[(),:]))""",
                    re.ASCII)
_COMPARE = {"eq", "ne", "gt", "ge", "lt", "le"}
_ARITH = {"add", "sub", "mul", "div", "divby", "mod", "has", "in"}


@dataclass
class _Expr:
    """SQL 조각 둘 — `sql` 은 null 이 남을 수 있는 꼴(고르기에는 같다), `strict` 는 비교의 null 을 거짓으로 굳힌 꼴(not 안에서 쓴다)."""
    kind: str                   # str · num · bool · null
    sql: str
    params: list
    strict: str | None = None
    literal: bool = False

    @property
    def firm(self) -> str:
        return self.strict or self.sql


class _Parser:
    def __init__(self, text: str, es: EntitySet):
        if len(text) > MAX_TEXT:
            raise bad(f"$filter 가 너무 깁니다({len(text):,}자 · 상한 {MAX_TEXT:,}자).")
        self.es, self.toks, self.i, self.depth = es, [], 0, 0
        at, end = 0, len(text.rstrip())
        while at < end:
            m = _TOKEN.match(text, at)
            if m is None:
                raise bad(f"$filter 의 {at + 1}번째 글자부터 읽지 못했습니다 — {text[at:at + 20].strip()!r}")
            self.toks.append((m.lastgroup, m[m.lastgroup]))
            at = m.end()

    def peek(self) -> tuple[str | None, str]:
        return self.toks[self.i] if self.i < len(self.toks) else (None, "")

    def take(self) -> tuple[str | None, str]:
        t = self.peek()
        self.i += 1
        return t

    def expect(self, op: str) -> None:
        kind, v = self.take()
        if (kind, v) != ("op", op):
            raise bad(f"$filter 에서 {op!r} 가 올 자리에 {v or '끝'!r} 가 왔습니다.")

    def whole(self) -> _Expr:
        e = self.either()
        if self.peek()[0] is not None:
            raise bad(f"$filter 에서 {self.peek()[1]!r} 앞이 어긋났습니다.")
        return self.boolean(e, "$filter")

    def boolean(self, e: _Expr, where: str) -> _Expr:
        if e.kind != "bool":
            raise bad(f"{where} 자리에는 참 · 거짓이 되는 식이 와야 합니다.")
        return e

    def either(self) -> _Expr:
        return self._chain("or", self.both)

    def both(self) -> _Expr:
        return self._chain("and", self.compare)

    def _chain(self, word: str, inner) -> _Expr:
        left = inner()
        while self.peek() == ("id", word):
            self.take()
            right = inner()
            self.boolean(left, word), self.boolean(right, word)
            w = word.upper()
            left = _Expr("bool", f"({left.sql} {w} {right.sql})", left.params + right.params, f"({left.firm} {w} {right.firm})")
        return left

    def compare(self) -> _Expr:
        left = self.primary()
        kind, op = self.peek()
        if kind == "id" and op in _ARITH:
            raise unsupported(f"$filter 의 {op} 는 받지 않습니다.")
        if kind != "id" or op not in _COMPARE:
            return left
        self.take()
        right = self.primary()
        if self.peek()[0] == "id" and self.peek()[1] in _ARITH:
            raise unsupported(f"$filter 의 {self.peek()[1]} 는 받지 않습니다.")
        if left.kind != right.kind and "null" not in (left.kind, right.kind):
            raise bad(f"$filter 의 {op} 가 서로 다른 꼴을 견줍니다({left.kind} · {right.kind}).")
        a, b, params = left.sql, right.sql, left.params + right.params
        if op in ("eq", "ne"):
            return _Expr("bool", f"({a} {'IS' if op == 'eq' else 'IS NOT'} {b})", params)
        if "bool" in (left.kind, right.kind):
            raise unsupported("참 · 거짓 칸은 eq · ne 로만 견줍니다.")
        sign = {"gt": ">", "ge": ">=", "lt": "<", "le": "<="}[op]
        if op in ("ge", "le") and ("null" in (left.kind, right.kind) or not (left.literal or right.literal)):
            # 두 쪽이 다 null 이면 참이다(eq 의 규칙) — 한쪽이 null 아닌 상수면 그럴 수 없어 아래의 단순한 꼴(색인을 탄다)로 간다
            both = f"({a} IS {b} OR COALESCE({a} {sign} {b}, 0))"
            return _Expr("bool", both, params * 2)
        return _Expr("bool", f"({a} {sign} {b})", params, f"COALESCE({a} {sign} {b}, 0)")

    def primary(self) -> _Expr:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise bad(f"$filter 의 괄호 · 함수가 너무 깊습니다(상한 {MAX_DEPTH}).")
        try:
            return self._primary()
        finally:
            self.depth -= 1

    def _primary(self) -> _Expr:
        kind, v = self.take()
        if kind == "op" and v == "(":
            e = self.either()
            self.expect(")")
            return e
        if kind == "str":
            return _Expr("str", "?", [v[1:-1].replace("''", "'")], literal=True)
        if kind == "num":
            return _Expr("num", "?", [_number(v)], literal=True)
        if kind != "id":
            raise bad(f"$filter 에서 식이 올 자리에 {v or '끝'!r} 가 왔습니다.")
        if v == "null":
            return _Expr("null", "NULL", [], literal=True)
        if v in ("true", "false"):
            return _Expr("bool", "1" if v == "true" else "0", [], literal=True)
        if v == "not":
            e = self.boolean(self.primary(), "not")
            return _Expr("bool", f"(NOT {e.firm})", e.params)
        if self.peek() == ("op", "("):
            return self.call(v)
        t = self.es.by_name[_column(v, self.es)].type
        return _Expr("str" if t == STR else "bool" if t == BOOL else "num", f'"{v}"', [])

    def call(self, name: str) -> _Expr:
        if name not in FILTER_FUNCTIONS:
            raise unsupported(f"함수 {name[:40]} 는 받지 않습니다 — 되는 것은 {' · '.join(FILTER_FUNCTIONS)} 입니다.")
        self.expect("(")
        args = [self.either()]
        while self.peek() == ("op", ","):
            self.take()
            args.append(self.either())
        self.expect(")")
        want = 2 if name in ("contains", "startswith", "endswith") else 1
        if len(args) != want or any(a.kind not in ("str", "null") for a in args):
            raise bad(f"{name} 은 글자 {want}개를 받습니다.")
        a = args[0]
        if want == 1:
            sql = {"tolower": "u_lower({0})", "toupper": "u_upper({0})", "trim": "u_trim({0})", "length": "length({0})"}[name].format(a.sql)
            return _Expr("num" if name == "length" else "str", sql, a.params)
        b = args[1]
        if name == "contains":
            return _Expr("bool", f"(instr({a.sql}, {b.sql}) > 0)", a.params + b.params)
        if name == "startswith":
            return _Expr("bool", f"(substr({a.sql}, 1, length({b.sql})) = {b.sql})", a.params + b.params * 2)
        return _Expr("bool", f"(substr({a.sql}, length({a.sql}) - length({b.sql}) + 1) = {b.sql} AND length({a.sql}) >= length({b.sql}))",
                     a.params * 2 + b.params * 2 + a.params + b.params)


def _number(text: str) -> int | float:
    if re.fullmatch(r"[+-]?\d+", text):
        n = int(text)
        if not -_INT64 <= n < _INT64:
            raise bad(f"정수 {text[:30]} 이 64비트를 넘습니다.")
        return n
    v = float(text)
    if v in (float("inf"), float("-inf")):
        raise bad(f"수 {text[:30]} 이 배정밀도를 넘습니다.")
    return v


def compile_filter(text: str, es: EntitySet) -> tuple[str, list]:
    e = _Parser(text, es).whole()
    return e.sql, e.params
