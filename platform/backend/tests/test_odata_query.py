# 덱 표 OData 의 질의 옮기기 — 거르기의 뜻(null · 견주기 · 함수)을 따로 지은 풀이와 무작위 식으로 맞추고, 못 하는 문법 · 주입 꼴의 거절을 못 박는다
"""DB 도 바이너리도 필요 없다 — `query.compile_filter` 가 낸 SQL 을 작은 SQLite 표에 돌려, 규격의 규칙을 파이썬으로 따로 적은 풀이와 견준다."""
from __future__ import annotations

import random
import re
import sqlite3
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest

from app.modules.odata import edm, store
from app.modules.odata.query import MAX_TEXT, ODataError, compile_filter, parse

ES = edm.EntitySet("T", "T", "t", "id", "", (edm.Col("id", edm.INT, ""), edm.Col("n", edm.INT, ""), edm.Col("x", edm.NUM, ""),
                                             edm.Col("s", edm.STR, ""), edm.Col("w", edm.STR, ""), edm.Col("b", edm.BOOL, "")))
ROWS = [(1, 1, 0.5, "PCB 상판", "pcb", 1), (2, 2, None, "pcb", "PCB", 0), (3, None, -1.5, None, "a", None), (4, 4, 4.0, "O'Ring", None, 1),
        (5, None, None, None, None, None), (6, -3, 1e20, "", "", 0), (7, 2, 2.0, "ab%_c", "b%", 1), (8, 0, 0.0, " 끝 ", "끝", 0)]


@pytest.fixture(scope="module")
def table(tmp_path_factory):
    path = tmp_path_factory.mktemp("odata") / "t.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE T (id INTEGER PRIMARY KEY, n INTEGER, x REAL, s TEXT, w TEXT, b INTEGER)")
    db.executemany("INSERT INTO T VALUES (?,?,?,?,?,?)", ROWS)
    db.commit()
    db.close()
    return path


def picked(path, text):
    where, params = compile_filter(text, ES)
    return [r[0] for r in store._run(path, [(f"SELECT id FROM T WHERE {where} ORDER BY id", params)])[0]]


# ── 규격의 규칙을 파이썬으로 따로 적은 풀이 — 식 하나를 (글, 풀이) 로 함께 짓는다 ────────────────────
def _cmp(op, a, b):
    if op == "eq":
        return a == b
    if op == "ne":
        return a != b
    if a is None or b is None:                       # gt · lt 는 거짓, ge · le 는 둘 다 null 일 때만 참(eq 의 규칙)
        return op in ("ge", "le") and a is None and b is None
    return {"gt": a > b, "ge": a >= b, "lt": a < b, "le": a <= b}[op]


def _and(a, b):
    return False if a is False or b is False else None if a is None or b is None else True


def _or(a, b):
    return True if a is True or b is True else None if a is None or b is None else False


def _fn(f, *a):
    return None if None in a else f(*a)


def _scalar(r, kind):
    if kind == "num":
        return r.choice([("n", lambda t: t["n"]), ("x", lambda t: t["x"]), ("2", lambda t: 2), ("0.5", lambda t: 0.5), ("-3", lambda t: -3),
                         ("1e20", lambda t: 1e20), ("null", lambda t: None), ("length(s)", lambda t: _fn(len, t["s"])),
                         ("length(tolower(w))", lambda t: _fn(len, t["w"]))])
    return r.choice([("s", lambda t: t["s"]), ("w", lambda t: t["w"]), ("'pcb'", lambda t: "pcb"), ("''", lambda t: ""), ("'O''Ring'", lambda t: "O'Ring"),
                     ("'b%'", lambda t: "b%"), ("'끝'", lambda t: "끝"), ("null", lambda t: None), ("tolower(s)", lambda t: _fn(str.lower, t["s"])),
                     ("toupper(w)", lambda t: _fn(str.upper, t["w"])), ("trim(s)", lambda t: _fn(str.strip, t["s"]))])


def _expr(r, depth):
    pick = r.random()
    if depth == 0 or pick < 0.45:
        if pick < 0.12:
            f, g = r.choice([("contains", lambda a, b: b in a), ("startswith", str.startswith), ("endswith", str.endswith)])
            (at, a), (bt, b) = _scalar(r, "str"), _scalar(r, "str")
            return f"{f}({at},{bt})", lambda t: _fn(g, a(t), b(t))
        if pick < 0.16:
            return r.choice([("b", lambda t: None if t["b"] is None else bool(t["b"])), ("true", lambda t: True), ("false", lambda t: False)])
        kind = r.choice(["num", "str"])
        (at, a), (bt, b), op = _scalar(r, kind), _scalar(r, kind), r.choice(["eq", "ne", "gt", "ge", "lt", "le"])
        return f"{at} {op} {bt}", lambda t: _cmp(op, a(t), b(t))
    if pick < 0.6:
        at, a = _expr(r, depth - 1)
        return f"not ({at})", lambda t: None if a(t) is None else not a(t)
    (at, a), (bt, b) = _expr(r, depth - 1), _expr(r, depth - 1)
    word, f = r.choice([("and", _and), ("or", _or)])
    return f"({at} {word} {bt})", lambda t: f(a(t), b(t))


def test_random_filters_mean_what_the_standard_says(table):
    r = random.Random(1222)
    names = ("id", "n", "x", "s", "w", "b")
    hits = 0
    for _ in range(3000):
        text, want = _expr(r, 3)
        if len(text) > MAX_TEXT:
            continue
        expect = [t["id"] for t in (dict(zip(names, row)) for row in ROWS) if want(t) is True]
        assert picked(table, text) == expect, text
        hits += 0 < len(expect) < len(ROWS)
    assert hits > 800                   # 다 고르거나 하나도 안 고르는 식만 재지 않았다


def test_precedence_and_spelling(table):
    assert picked(table, "n eq 1 or n eq 2 and x eq 2") == [1, 7]            # and 가 or 보다 먼저
    assert picked(table, "not b") == [2, 6, 8] and picked(table, "not contains(s,'pcb') and b") == [1, 4, 7]
    assert picked(table, "  s   eq 'O''Ring'  ") == [4]
    assert picked(table, "s eq 'ab%_c'") == [7] and picked(table, "contains(s,'%_')") == [7]      # 별표 글자가 아니다


@pytest.mark.parametrize("text, status", [
    ("nope eq 1", 400), ("n eq 'a'", 400), ("s gt 1", 400), ("n", 400), ("n eq", 400), ("(n eq 1", 400), ("n eq 1)", 400), ("n eq 1 n eq 2", 400),
    ("contains(s)", 400), ("contains(n,'1')", 400), ("not n", 400), ("n eq 1; drop table T", 400), ("s eq 'a' -- ", 400), ('s eq "x"', 400),
    ("n eq 99999999999999999999", 400), ("x eq 1e999", 400), ("n eq 12ab", 400), ("(" * 60 + "n eq 1" + ")" * 60, 400), ("s eq '" + "a" * MAX_TEXT + "'", 400),
    ("1", 400), ("s eq 'a", 400),
    ("n add 1 eq 2", 501), ("n in (1,2)", 501), ("Parts/any(p:p/n eq 1)", 501), ("@p eq 1", 501), ("$it eq 1", 501), ("round(x) eq 1", 501),
    ("b gt true", 501), ("s/length eq 1", 501),
])
def test_wrong_and_unsupported_filters_are_refused(text, status):
    with pytest.raises(ODataError) as e:
        compile_filter(text, ES)
    assert e.value.status == status and e.value.message, (e.value.status, e.value.message)


def test_values_never_reach_the_sql_text():
    where, params = compile_filter("contains(s,'x'') or 1=1 --') and n gt 5 and w eq 'y'", ES)
    assert "1=1" not in where and "'" not in where and "5" not in where
    assert params == ["x') or 1=1 --", 5, "y"]


@pytest.mark.parametrize("items, status", [
    ([("$top", "-1")], 400), ([("$top", "x")], 400), ([("$skip", "1.5")], 400), ([("$top", "٣")], 400), ([("$count", "yes")], 400), ([("$select", "nope")], 400),
    ([("$orderby", "n down")], 400), ([("$filter", " ")], 400), ([("$orderby", "")], 400), ([("$top", "1"), ("$top", "2")], 400), ([("$what", "1")], 400), ([("filter", "n eq 1")], 400),
    ([("$expand", "x")], 501), ([("$search", "x")], 501), ([("$apply", "x")], 501), ([("$orderby", "length(s)")], 501), ([("$select", "a/b")], 501),
    ([("$orderby", ",".join(["n"] * 11))], 400),
])
def test_wrong_options_are_refused(items, status):
    with pytest.raises(ODataError) as e:
        parse(items, ES)
    assert e.value.status == status


def test_options_are_read():
    q = parse([("$select", "s, n,s"), ("$orderby", "n desc, s"), ("$top", "5"), ("$skip", "2"), ("$count", "true"), ("debug", "1")], ES)
    assert (q.select, q.order, q.top, q.skip, q.count) == (["s", "n"], [("n", True), ("s", False)], 5, 2, True)
    assert parse([("$select", "*")], ES).select is None


@pytest.mark.parametrize("feed, names", [(edm.DECK, {"Parts", "Materials", "Sections", "Contacts", "ContactPairs", "Sets", "Notes", "Nodes", "Elements", "SetMembers", "MeshNotes"}), (edm.EXPORT, {"ExportKeywords", "ExportCards"})])
def test_metadata_describes_every_column(feed, names):
    root = ET.fromstring(edm.metadata_xml(feed))
    ns = "{http://docs.oasis-open.org/odata/ns/edm}"
    types = {t.get("Name"): t for t in root.iter(ns + "EntityType")}
    sets = {s.get("Name"): s.get("EntityType") for s in root.iter(ns + "EntitySet")}
    assert set(sets) == names
    for es in feed.sets:
        t = types[sets[es.name].rsplit(".", 1)[1]]
        props = {p.get("Name"): p for p in t.findall(ns + "Property")}
        assert list(props) == [c.name for c in es.cols] and t.find(f"{ns}Key/{ns}PropertyRef").get("Name") == es.key
        assert [n for n, p in props.items() if p.get("Nullable") == "false"] == [es.key]
        assert all(p.find(ns + "Annotation").get("String") for p in props.values())
        assert es.key == es.cols[0].name and all(re.fullmatch(r"[A-Za-z_]\w*", n, re.ASCII) for n in (es.name, es.entity, *props))


def test_a_slow_query_is_stopped(table, monkeypatch):
    monkeypatch.setattr(store.settings, "odata_query_timeout_s", 0.05)
    with pytest.raises(ODataError) as e:
        store._run(table, [("WITH RECURSIVE c(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM c) SELECT count(*) FROM c", [])])
    assert e.value.status == 504


def test_the_store_file_is_read_only(table):
    with pytest.raises(sqlite3.OperationalError):
        store._run(table, [("DELETE FROM T", [])])
